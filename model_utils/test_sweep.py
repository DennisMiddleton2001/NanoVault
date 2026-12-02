import os
import math
from pathlib import Path
from .load_model import LoadModel
from .vault_manager import VaultManager
from .vault_db import SidecarFile

# Lambda function to calculate the log scale unit
human_size = lambda s: f"{s / (1024 ** (i := int(math.log(s, 1024) if s > 0 else 0))):.2f} {['B','KB','MB','GB','TB'][i]}"

class AnalyzeModelsFolder:

    def __init__(self, env=None):
        self.env = env
        self.vault = VaultManager(self.env)
        self.manifest = list()

    def analyze_vault(self):
        self.target_dir = os.path.abspath(self.env.vault_dir)
        return self.run(vault=True)

    def analyze_active(self):
        self.target_dir = os.path.abspath(self.env.active_root)
        return self.run(vault=False)

    def print_report(self):
        print(f"{self.env.ico.get("SCAN")} Tensor Report")
        print(self.env.ico.sep(1))

        storage_size = 0

        for entry in self.manifest:

            size = os.path.getsize(entry["fq_path"])
            storage_size += size

            print(self.env.ico.sep(2))
            if entry["valid"]:
                print(f"{self.env.ico.get("DONE")}  | VALID - {entry['fq_path']}")
                print(f"     TensorCount {entry['tensor_count']} Size [{human_size(size)}]")
                
            else:
                print(f"{self.env.ico.get("ERR")} {entry['error']} - {entry['fq_path']}")
                print(f"     Size [{human_size(size)}]")
                print(f"     Re-download or check vault with test_sweep.py /vault/path/folder/")

        print(self.env.ico.sep(2))
        print(f"{self.env.ico.get("INFO")} Model Storage Size {human_size(storage_size)}")

    def run(self, vault=False):

        self.target_dir = self.env.active_root if not vault else self.env.vault_dir
        start_idx = len(self.target_dir)
        validation_key = "vault" if vault else "active"
        invalid_tensors = list()
        unchecked_tensors = list()
        total_size = 0
        invalid_count = 0
                
        for root, _, files in os.walk(self.target_dir):
            for file in files:
                fq_path = os.path.join(root, file)
                short_path = os.path.join(root[start_idx:])
                model_name = Path(file).name
                model_ext = Path(file).suffix

                model_entry = {
                    "model_name": model_name,
                    "model_path": f"{os.path.join(short_path[1:])}"
                }
                
                loader = LoadModel(self.env, model_entry=model_entry, validation_key=validation_key)

                if not model_ext in loader.supported_extensions:
                    continue

                # In theory, if it's in an installed workflow, we should be 
                # able to find its node type and active path in the sidecar
                # even if it's been trimmed.
                sc = SidecarFile(env=self.env, model_entry=model_entry)
                if sc.get_hash():
                    sc_model_entry = sc.sidecar_info.get("model_entry", None)
                    if sc_model_entry:
                        model_entry.update(sc_model_entry)
                else:
                    #If it has no hash, nuke it.
                    sc.delete_sidecar()

                # Analyze the model.
                load_model_entry = loader.analyze()
                # Get the size info.
                load_model_entry.update(self.vault.get_sizes(model_entry=model_entry))
                # Pack it all into the model_entry.
                model_entry.update(load_model_entry)
                if model_entry['status'] in ["unchecked"]:
                    unchecked_tensors.append(file)
                elif not model_entry['valid']:
                    invalid_tensors.append(file)
                self.manifest.append(model_entry)
                total_size += model_entry.get(f"{validation_key}_size", 0)

        response = {
            f"{validation_key}_usage" : total_size, 
            validation_key : self.manifest, 
            "errors" : {
                "invalid_count"   : len(invalid_tensors),
                "invalid_tensors" : invalid_tensors,
                "unchecked_count" : len(unchecked_tensors),
                "unchecked_tensors" : unchecked_tensors
            }
        }

        if len(invalid_tensors) > 0:
            print(f"{self.env.ico.get('ERR',__class__)} {len(invalid_tensors)} invalid tensors found.")
            print(f"{self.env.ico.get('INFO',__class__)} Sidecar files were deleted for invalid tensors.")
        
        if len(unchecked_tensors) > 0:
            print(f"{self.env.ico.get('ALRT',__class__)} {len(unchecked_tensors)} unchecked tensors found.")
            print(f"{self.env.ico.get('INFO',__class__)} Check vault and workflows.")

        if len("colleted") > 0:
            print(f"{self.env.ico.get('INFO',__class__)} {len(self.manifest)} tensors found.")
            print(f"{self.env.ico.get('INFO',__class__)} Total storage size: {human_size(total_size)}")

        return response




