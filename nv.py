import os
import sys
import json
from model_utils.nano_arch import SovereignManager



workspace_folder = "/home/darth-tedious/.sovereign-ai/ComfyUI/user/default/workflows/"
#region USAGE
def print_usage():
    print(f"****DANGER!!!  POWER USER ZONE*****")
    print(f"")
    print(f"Visit us at https://www.amnanotech.com")
    print(f"")
    print(f"USAGE:")
    print(f"")
    print(f" --config : Print NanoVault configuration and show errors.")
    print(f"")
    print("WORKFLOW TOOLS - These affect the specified workflow only")
    print("  --list-workflows : Creates a json report of all dependencies in a folder")
    print("  --a  :  Add models: Download=>Vault=>Deploy")
    print("  --as :  Add models: Download=>Deploy - good for staging spot instances where vault isn't needed")
    print("  --t  :  Trim models: VaultActive=>DeleteActive")
    print("  --i  :  Ingest models: VaultActive (no delete)")
    print("  --e  :  Evict! DeleteActive, DeleteVaulted(unless excluded in config.json)")
    print(f"")
    print("MODEL FILE TOOLS")
    print("  --audit-model   :  Find workflows that reference a model name and report the results.")
    print("  --model         :  Print debug info for a single model file (output is large).")
    print("  --scan-active   :  Health check .safetensors in ComfyUI/models folders.")
    print("  --scan-vault    :  Health check .safetensors in NanoVault.")
    print("  --single-add    :  Download, vault, and install a single model")
    print("  --single-spot   :  Download and install a single model (only to active).")
    print("  --rebuild-vault :  Rebuilds vault metadata using existing workflows.")
    print("  --gc-vault      :  Move unreferenced vault files to download cache folder (run rebuild first).")
    print(f"")
    print("  EXAMPLES:")
    print("         --audit-model 'ae.safetensors' 'optional/workflows/folder'")
    print("         --list_workflows '../ComfyUI/user/default/workflows/'")
    print("         --a '/path/to/comfyworkflow.json'")
    print("         --t '/path/to/comfyworkflow.json'")
    print("         --scan-active")
    print("         --model '/path/to/vae_volcano.safetensors'")
    print("         --single-add 'filename.safetensors' 'models_subfolder' 'https://url.com'")
    print("         --single-spot 'filename.safetensors' 'models_subfolder' 'https://url.com'")
    print("         --st 'vae' 'vae_volcano.safetensors'")
    print("         --sf 'https://some.url.com/path/vae_volcano.safetensors' 'vae' 'vae_volcano.safetensors'")
    print("         --rebuild-vault /path/to/workflows folder\n")
    print("           WARNING: Vault rebuild is slow.  Rebuild vault only if changing hash methods or if the")
    print("           sidecar format changes between versions. Delete old sidecar files before rebuilding (recommended).")
    print("           ")

#endregion


args = sys.argv
del args[0]
argc = len(sys.argv)

mgr = SovereignManager(banner=True, version="1.3.1")
if len(args) and mgr.is_valid_command(args[0]):
    results = mgr.execute(args)
    print(json.dumps(results, indent = 2))
else:
    print_usage()


