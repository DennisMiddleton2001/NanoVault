import os
from .vault_manager import VaultManager
from .vault_db import SidecarFile

class PurgePipeline:
    #Orchestrates the complete and permanent removal of workflow assets from all storage.
    def __init__(self, env = None, workflow = None):
        self.env = env
        self.vault = VaultManager(self.env)
        self.model_list = workflow.get("model_list", [])
        self.id = workflow.get("id", 0)
        self.revision = workflow.get("revision", 0)


    def immune_to_purge(self, name):
        return True if name in self.env.immutable else False

    # Runs the purge pipeline for a list of target models.
    def run(self):
        response = {
            "command"    : "PurgePipeline",
            "attempted"  : len(self.model_list),
            "successful" : int(0),
            "active"     : [],
            "download"   : [],
            "vault"      : [],
            "failed"     : [],
            "purged"     : [],
            "excluded"   : [],
            "message"    : "Purge in progress."
        }
        
        print(f"{self.env.ico.get("SRCH",__class__)} {response["command"]} Evaluating {len(self.model_list)} workflow dependencies.).\n")
        print(self.env.ico.sep(1))
        for model_entry in self.model_list:
            print(f"{self.env.ico.get("ACT",__class__)} Evaluating dependency {model_entry["model_name"]}")
            self.env.ico.print_model_entry(model_entry=model_entry, prefix=f"        {self.env.ico.get("INFO")} ")           
            # 1. Hunt down and terminate the Active file
            active_fq_path = self.vault.get_active_fq_path(model_entry=model_entry)
            if os.path.exists(active_fq_path):
                os.remove(active_fq_path)
                print(f"{self.env.ico.get("DONE",__class__)} Trimmed from active.")
            else:
                print(f"{self.env.ico.get("DONE",__class__)} Not present in active.")

            if not self.vault.vault_check_online():
                print(f"{self.env.ico.get("ALRT",__class__)} Check vault status.")
                response["failed"].append(model_entry["model_name"])
                continue

            # Check if the file is on the exclusion list.
            immune = self.immune_to_purge(model_entry["model_name"])
            if immune:
                print(f"{self.env.ico.get("LOCK",__class__)} File excluded from purge.")
                print(self.env.ico.sep(2))
                response["excluded"].append(model_entry['model_name'])
                print(self.env.ico.sep(2))
                continue
            else:
                # Hunt down and terminate the Vault file. We don't care if it exists or not, we just want to make sure it's gone.
                sc = SidecarFile(self.env, model_entry=model_entry)
                sc.delete_sidecar()
                sc.delete_model()
                response["purged"].append(model_entry["model_name"])
                print(self.env.ico.sep(2))
                continue
        
        response["successful"] = len(response["excluded"])+len(response["purged"])

        if not response["attempted"]:
            response["message"] = "No models to purge."
        elif response["attempted"] and not response["successful"]:
            response["message"] = "Purge failed."
        elif response["successful"] < response["attempted"]:
            response ["message"] = "Purge completed with errors."
        else:
            response["message"] = "Purge successful"
        
        print(f"{self.env.ico.get("DONE",__class__)} {response['message']}.")
        return response

