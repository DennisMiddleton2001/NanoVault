import os
from xml.parsers.expat import model
from .vault_manager import VaultManager

class IngestPipeline:

    def __init__(self, env = None, model_list = None, workflow_data = None):
        self.env = env
        self.workflow_data = workflow_data
        self.model_list = model_list
        self.vault = VaultManager(self.env)
    
    def run(self):

        response = {
            "command"    : "IngestPipeline",
            "attempted"  : len(self.model_list),
            "successful" : int(0),
            "active"     : [],
            "download"   : [],
            "vault"      : [],
            "failed"     : [],
            "purged"     : [],
            "excluded"   : [],
            "message"    : "Ingest in progress."
        }

        print(f"{self.env.ico.get("SRCH",__class__)} {response["command"]} Evaluating {len(self.model_list)} workflow dependencies.).\n")
        print(self.env.ico.sep(1))
        for model_entry in self.model_list:
            print(f"{self.env.ico.get("ACT",__class__)} Evaluating dependency {model_entry["model_name"]}")
            self.env.ico.print_model_entry(model_entry=model_entry, prefix=f"        {self.env.ico.get("INFO")} ")

            # Step 1: Check if the file actually exists on the NVMe
            active_fq_path = self.vault.get_active_fq_path(model_entry=model_entry)
            if not os.path.exists(active_fq_path):
                print(f"{self.env.ico.get("WRN",__class__)} Model not found in active folder: {active_fq_path}")

                # Check to see if a valid copy exists in the vault.
                if self.vault.get_valid_vault_fq_path(model_entry=model_entry):
                    print(f"{self.env.ico.get("BOX",__class__)} Existing copy found in NanoVault.")
                    response["successful"] += 1
                    response["vault"].append(model_entry["model_name"])
                    print(self.env.ico.sep(2))
                    continue
                else:
                    print(f"{self.env.ico.get("ERR",__class__)} Model not found in NanoVault.")
                    response["failed"].append(model_entry["model_name"])
                    print(self.env.ico.sep(2))
                    continue

            # Check if VALIDATED model ALREADY in the NanoVault vault
            if self.vault.get_valid_vault_fq_path(model_entry=model_entry):
                print(f"{self.env.ico.get("BOX",__class__)} Existing copy found in NanoVault.")
                response["successful"] += 1
                response["vault"].append(model_entry["model_name"])
                print(self.env.ico.sep(2))
                continue

            # If not, ingest the model into the NanoVault without deleting the source file.
            if not self.vault.ingest_to_vault(model_entry=model_entry, validation_key="active", delete_source=False):
                print(f"{self.env.ico.get('BOX',__class__)} Ingest failure.")
                response['failed'].append(model_entry["model_name"])
                print(self.env.ico.sep(2))
                continue
            
            response["successful"] += 1
            response["active"].append(model_entry["model_name"])
            print(self.env.ico.sep(2))


        if response["attempted"] and not response["successful"]:
            response["message"] = "Ingest failed."
        elif response["attempted"] != response["successful"]:
            response["message"] = "Ingest completed with errors."
        else:
            response["message"] = "Ingest successful."

        print(f"{self.env.ico.get("DONE",__class__)} {response['message']}.")
        return response


