import os
import sys
import shutil

from .model_fetcher import ModelFetcher
from .vault_manager import VaultManager

class DeploymentPipeline:

    def __init__(self, env = None, workflow_data = None, spot_install = False):
        self.env = env
        self.workflow_data = workflow_data
        self.model_list = workflow_data.get("model_list", [])
        self.vault = VaultManager(self.env)
        self.fetcher = ModelFetcher(self.env)
        self.spot_install = spot_install

    def run(self):
        response = {
            "command"    : "DeploymentPipeline" if not self.spot_install else "SpotDeploymentPipeline",
            "attempted"  : len(self.workflow_data.get("model_list")),
            "successful" : int(0),
            "active"     : [],
            "download"   : [],
            "vault"      : [],
            "failed"     : [],
            "purged"     : [],
            "excluded"   : [],
            "message"    : "Deployment in progress."
        }

        print(f"{self.env.ico.get("SRCH",__class__)} {response["command"]} Evaluating {len(self.model_list)} workflow dependencies.).\n")
        print(self.env.ico.sep(1))

        for model_entry in self.workflow_data.get("model_list"):
            # Check if model exists in active path.
            print(f"{self.env.ico.get("ACT",__class__)} Evaluating dependency {model_entry["model_name"]}")
            self.env.ico.print_model_entry(model_entry=model_entry, prefix=f"        {self.env.ico.get("INFO")} ")
            
            active_fq_path = self.vault.get_active_fq_path(model_entry)
            if os.path.exists(active_fq_path):
                load_model_entry = self.vault.validate_file_structure(model_entry, validation_key="active")
                if (load_model_entry['valid']):
                    model_entry.update(load_model_entry)
                    print(f"{self.env.ico.get("DONE",__class__)} Exists in active configuration.")
                    print(self.env.ico.sep(2))
                    response['active'].append(model_entry["model_name"])
                    continue
                else:
                    print(f"{self.env.ico.get("WRN",__class__)} Exists, but corrupted in active configuration.")
                    os.remove(model_entry["fq_path"])

            # Check if model exists in NanoVault
            print(f"{self.env.ico.get("ACT",__class__)} Checking NanoVault for '{model_entry["model_name"]}'.")
            vault_path = self.vault.get_valid_vault_fq_path(model_entry)
            if vault_path:
                print(f"{self.env.ico.get("ACT",__class__)} Located in NanoVault.")
                if self.vault.deploy_from_vault(model_entry=model_entry):
                    print(f"{self.env.ico.get("BOX",__class__)} Deployed from Nanovault.")
                    print(self.env.ico.sep(2))
                    response["vault"].append(model_entry["model_name"])
                    continue
                else:
                    # Vault file is valid, but deployment failed. This is a destination failure.
                    print(f"{self.env.ico.get('ERR', __class__)} Error deploying '{model_entry['model_name']}' Copy from vault failed. Please check the destination path and permissions.")
                    print(self.env.ico.sep(2))
                    response["failed"].append(model_entry["model_name"])
                    continue

            # File doesn't exist in vault. Not a failure yet.
            print(f"{self.env.ico.get('WRN',__class__)} Valid vault file not found.")

            # See if we downloaded it completely or partially.
            staging_fq_path = self.vault.get_staging_fq_path(model_entry=model_entry)
            if not os.path.exists(staging_fq_path):
                # If the file doesn't exist in the cache, it's easy. Just download it.
                staging_fq_path = self.fetcher.download_to_cache(model_entry)
            else:
                # If it does exist, we need to know whether it's worth continuing the download or deleting it.
                cache_model_entry = self.vault.validate_file_structure(model_entry=model_entry.copy(),validation_key="download")

                error_message = cache_model_entry.get("error", None)
                continue_download = False if error_message and error_message.find("CONTINUE_DOWNLOAD") == -1 else True
                
                if cache_model_entry["valid"]:
                    print(f"{self.env.ico.get("COMM",__class__)} Valid file found in download cache.")
                elif not cache_model_entry["valid"] and continue_download:
                    print(f"{self.env.ico.get("COMM",__class__)} Truncated tensor found, continuing download.")
                elif not cache_model_entry["valid"] and not continue_download:
                    print(f"{self.env.ico.get("WRN",__class__)} Deleting corrupted download file.")
                    os.remove(staging_fq_path)

                # Decide whether to attempt a re-download.
                if not cache_model_entry["valid"]:
                    model_url = model_entry.get("model_url", "")
                    if not model_url or not len(model_url):
                        print(f"{self.env.ico.get("WRN",__class__)} No download url.")
                    else:
                        print(f"{self.env.ico.get('COMM',__class__)} Downloading to cache.")
                        staging_fq_path = self.fetcher.download_to_cache(model_entry)

            if not staging_fq_path or not os.path.exists(staging_fq_path):
                print(f"{self.env.ico.get("ERR",__class__)} Missing or invalid file in download cache.")
                response["failed"].append(model_entry["model_name"])
                print(self.env.ico.sep(2))
                continue

            # Skip vault ingest if spot install.
            if not self.spot_install:
                if not self.vault.ingest_to_vault(model_entry=model_entry, validation_key="download", delete_source=True):
                    print(f"{self.env.ico.get("ERR",__class__)} Ingestion failed.")
                    response["failed"].append(model_entry["model_name"])
                    print(self.env.ico.sep(2))
                    continue
                print(f"{self.env.ico.get("COMM",__class__)} Ingested from internet download.")

            print(f"{self.env.ico.get("ACT",__class__)} Starting deployment.")

            if not self.spot_install:
                if not self.vault.deploy_from_vault(model_entry=model_entry):
                    print(f"{self.env.ico.get("ERR",__class__)} Deployment failed.")
                    response["failed"].append(model_entry["model_name"])
                    print(self.env.ico.sep(2))
                    continue
            else:
                if not self.vault.deploy_from_cache(model_entry=model_entry):
                    print(f"{self.env.ico.get("ERR",__class__)} Deployment failed.")
                    response["failed"].append(model_entry["model_name"])
                    print(self.env.ico.sep(2))
                    continue

            print(f"{self.env.ico.get("DONE",__class__)} Deployment complete.")
            response["download"].append(model_entry["model_name"])
            print(self.env.ico.sep(2))

        print(self.env.ico.sep(1))

        response["successful"] = len(response["active"])+len(response["download"])+len(response["vault"])+len(response["purged"])+len(response["excluded"])

        if response["successful"] == 0:
            response["message"] = "Deployment failed."
        elif response["successful"] == response["attempted"]:
            response["message"] = "Deployment completed."
        elif response['successful'] < response['attempted']:
            response["message"] = "Deployment completed with errors."
        
        print(f"{self.env.ico.get("DONE",__class__)} {response['message']}.")
        return response
