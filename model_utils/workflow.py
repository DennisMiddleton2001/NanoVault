import os
import json
from .vault_manager import VaultManager


class WorkflowEnumerator:
    def __init__(self, env=None, workflow_root=None):
        self.env = env
        self.vault = VaultManager(self.env)
        self.workflow_root = workflow_root

    def run(self):
        all_workflows = []
        if not self.workflow_root or not os.path.isdir(self.workflow_root):
            return all_workflows

        for root, _, files in os.walk(self.workflow_root):
            files.sort(key=str.lower)
            for file in files:
                if not file.lower().endswith(".json"):
                    continue

                fq_path = os.path.join(root, file)
                workflow_data = WorkflowParser(self.env, fq_path).get_required_models()

                if not workflow_data.get("id"):
                    continue

                workflow_entry = {
                    "workflow_id": workflow_data["id"],
                    "revision": workflow_data["revision"],
                    "name": file,
                    "fq_path": fq_path,
                    "active_size": 0,
                    "vault_size": 0,
                    "models": workflow_data["model_list"]
                }

                for model_entry in workflow_data["model_list"]:
                    workflow_entry["vault_size"] += model_entry.get("vault_size", 0)
                    workflow_entry["active_size"] += model_entry.get("active_size", 0)

                all_workflows.append(workflow_entry)

        return all_workflows


class WorkflowParser:
    IGNORED_NODE_TYPES = {"MarkdownNote", "Note", "PrimitiveString"}

    DEFAULT_NODE_TYPE_TO_FOLDER = {
        "CheckpointLoaderSimple": "checkpoints",
        "CheckpointLoader": "configs",
        "CLIPVisionLoader": "clip_vision",
        "CLIPLoader": "clip",
        "CLIPLoaderGGUF": "text_encoders",
        "DualCLIPLoader": "text_encoders",
        "DualCLIPLoaderGGUF": "text_encoders",
        "UNETLoader": "unet",
        "UnetLoaderGGUF": "diffusion_models",
        "VAELoader": "vae",
        "LoraLoader": "loras",
        "LoraLoaderModelOnly": "loras",
        "ControlNetLoader": "controlnet",
        "LatentUpscaleModelLoader": "upscale_models",
        "LoadBackgroundRemovalModel": "background_removal",
        "UpscaleModelLoader": "upscale_models",
    }

    def __init__(self, env=None, fq_path=None):
        self.fq_path = fq_path
        self.env = env
        self.valid_exts = (
            ".safetensors", ".ckpt", ".pt", ".pth",
            ".bin", ".gguf", ".onnx", ".sft"
        )

        self.NODE_TYPE_TO_FOLDER = dict(self.DEFAULT_NODE_TYPE_TO_FOLDER)
        self._load_custom_path_mappings()

        try:
            with open(self.fq_path, "r", encoding="utf-8") as f:
                self.workflow = json.load(f)
        except Exception:
            self.workflow = {}

        self.workflow_name = self.fq_path
        self.id = self.workflow.get("id", "")
        self.revision = self.workflow.get("revision", "")
        if not self.id:
            self.workflow = {}

        self.vault = VaultManager(self.env)

    def _load_custom_path_mappings(self):
        model_path_map = os.path.join(".", "config_path_map.json")
        if not os.path.exists(model_path_map):
            return
        try:
            with open(model_path_map, "r", encoding="utf-8") as f:
                custom_node_paths = json.load(f)
            if isinstance(custom_node_paths, dict):
                self.NODE_TYPE_TO_FOLDER.update(custom_node_paths)
        except Exception:
            pass

    def _is_model_filename(self, val):
        if not isinstance(val, str) or "\n" in val:
            return False
        return val.strip().lower().endswith(self.valid_exts)

    def _build_subgraph_map(self):
        """Returns {subgraph_id: full_subgraph_dict} from both ComfyUI locations."""
        subgraph_map = {}

        definitions = self.workflow.get("definitions") or {}
        for sg in definitions.get("subgraphs") or []:
            sg_id = sg.get("id")
            if sg_id:
                subgraph_map[sg_id] = sg

        extra_subgraphs = (
            self.workflow.get("extra", {}).get("ds", {}).get("subgraphs") or []
        )
        for sg in extra_subgraphs:
            sg_id = sg.get("id")
            if sg_id and sg_id not in subgraph_map:
                subgraph_map[sg_id] = sg

        return subgraph_map

    def _extract_outer_widget_map(self, node):
        """Maps input/widget names to their selected values on a subgraph wrapper node."""
        named = {}

        # Prefer widgets_values_named when present
        widgets_named = node.get("widgets_values_named")
        if isinstance(widgets_named, dict):
            named.update(widgets_named)

        # Fallback: align widget-bearing inputs with positional widgets_values
        widgets_values = node.get("widgets_values")
        if isinstance(widgets_values, list):
            widget_inputs = [
                inp for inp in (node.get("inputs") or [])
                if isinstance(inp, dict) and inp.get("widget")
            ]
            for inp, val in zip(widget_inputs, widgets_values):
                inp_name = inp.get("name") or (inp.get("widget") or {}).get("name")
                if inp_name and inp_name not in named:
                    named[inp_name] = val

        return named

    def _resolve_subgraph_overrides(self, outer_node, subgraph_def):
        """
        Traces outer subgraph combo-box selections down to inner node IDs.
        Returns {str(inner_node_id): [override_model_filename, ...]}.
        """
        overrides = {}
        outer_values = self._extract_outer_widget_map(outer_node)
        if not outer_values:
            return overrides

        # Build link lookup inside the subgraph (supports both dict links and list links)
        link_targets = {}
        for link in subgraph_def.get("links") or []:
            if isinstance(link, dict):
                lid = link.get("id")
                tid = link.get("target_id")
                if lid is not None and tid is not None:
                    link_targets[lid] = str(tid)
            elif isinstance(link, list) and len(link) >= 4:
                link_targets[link[0]] = str(link[3])

        # 1. Trace via subgraph["inputs"] -> linkIds -> target_id
        for sg_input in subgraph_def.get("inputs") or []:
            inp_name = sg_input.get("name")
            if inp_name not in outer_values:
                continue
            val = outer_values[inp_name]
            if not self._is_model_filename(val):
                continue

            norm_val = val.strip().replace("\\", "/")
            link_ids = sg_input.get("linkIds") or sg_input.get("links") or []
            for lid in link_ids:
                target_id = link_targets.get(lid)
                if target_id:
                    overrides.setdefault(target_id, []).append(norm_val)

        # 2. Trace via properties.proxyWidgets (e.g. [["73", "clip_name"], ...])
        props = outer_node.get("properties") or {}
        for proxy in props.get("proxyWidgets") or []:
            if isinstance(proxy, (list, tuple)) and len(proxy) >= 2:
                inner_id, widget_name = str(proxy[0]), proxy[1]
                val = outer_values.get(widget_name)
                if self._is_model_filename(val):
                    norm_val = val.strip().replace("\\", "/")
                    overrides.setdefault(inner_id, []).append(norm_val)

        return overrides

    def _extract_node_models(self, node, override_models=None):
        """Extracts all model filenames from a concrete node, preferring subgraph overrides."""
        if override_models:
            return list(override_models)

        found = []
        widgets = node.get("widgets_values")
        if isinstance(widgets, list):
            for val in widgets:
                if self._is_model_filename(val):
                    found.append(val.strip().replace("\\", "/"))
        elif isinstance(widgets, dict):
            for val in widgets.values():
                if self._is_model_filename(val):
                    found.append(val.strip().replace("\\", "/"))

        if not found:
            widgets_named = node.get("widgets_values_named")
            if isinstance(widgets_named, dict):
                for val in widgets_named.values():
                    if self._is_model_filename(val):
                        found.append(val.strip().replace("\\", "/"))

        return found

    def get_workflow_model_list(self):
        models_found = []
        subgraph_map = self._build_subgraph_map()

        def traverse_nodes(nodes, overrides=None, visited_subgraphs=None):
            if not nodes:
                return
            overrides = overrides or {}
            visited_subgraphs = visited_subgraphs or set()

            for node in nodes:
                if not isinstance(node, dict):
                    continue

                node_type = node.get("type")
                if not node_type or node_type in self.IGNORED_NODE_TYPES:
                    continue

                # Recursive case: subgraph UUID node
                if node_type in subgraph_map:
                    if node_type in visited_subgraphs:
                        continue
                    sg_def = subgraph_map[node_type]
                    child_overrides = self._resolve_subgraph_overrides(node, sg_def)
                    traverse_nodes(
                        sg_def.get("nodes") or [],
                        overrides=child_overrides,
                        visited_subgraphs=visited_subgraphs | {node_type},
                    )
                    continue

                node_id = str(node.get("id", ""))
                node_models = self._extract_node_models(node, overrides.get(node_id))
                if not node_models:
                    continue

                node_props = node.get("properties") or {}
                prop_models = node_props.get("models") or []

                for model_name in node_models:
                    model_url = ""
                    model_path = None

                    for prop_entry in prop_models:
                        prop_name = (prop_entry.get("name") or "").replace("\\", "/")
                        if prop_name == model_name:
                            model_url = prop_entry.get("url") or ""
                            model_path = prop_entry.get("directory")
                            break

                    if not model_path:
                        model_path = self.NODE_TYPE_TO_FOLDER.get(node_type, "")

                    models_found.append({
                        "node_type": node_type,
                        "model_name": model_name,
                        "model_path": model_path,
                        "model_url": model_url,
                    })

        root_nodes = list(self.workflow.get("nodes") or [])
        extra_subgraphs = (
            self.workflow.get("extra", {}).get("ds", {}).get("subgraphs") or []
        )
        for sg in extra_subgraphs:
            if "id" not in sg:
                root_nodes.extend(sg.get("nodes") or [])

        traverse_nodes(root_nodes)

        # Deduplicate preserving order
        unique_models = []
        seen = set()
        for model in models_found:
            sig = f"{model['model_path']}/{model['model_name']}"
            if sig not in seen:
                seen.add(sig)
                unique_models.append(model)

        return unique_models

    def get_required_models(self):
        workflow_data = {
            "id": self.id,
            "revision": self.revision,
            "workflow_name": self.workflow_name,
            "model_list": self.get_workflow_model_list(),
        }

        for model_entry in workflow_data["model_list"]:
            node_type = model_entry.get("node_type")
            model_path = model_entry.get("model_path")

            if not isinstance(model_path, str) or not model_path.strip():
                model_path = self.NODE_TYPE_TO_FOLDER.get(node_type) if node_type else None
                model_entry["model_path"] = model_path

            if not isinstance(model_path, str) or not model_path.strip():
                n = model_entry.get("model_name", "")
                warn_icon = self.env.ico.get("WRN", "")
                print(
                    f"{warn_icon}Warning: Model '{n}' in custom node type '{node_type}' "
                    f"has no model path. Update your workflow or add a mapping in "
                    f"'config_path_map.json' to avoid this warning."
                )
                continue

            sizes = self.vault.get_sizes(model_entry=model_entry)
            model_entry["active_size"] = sizes.get("active_size", 0)
            model_entry["vault_size"] = sizes.get("vault_size", 0)

        return workflow_data