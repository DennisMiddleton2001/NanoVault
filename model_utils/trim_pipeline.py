import os
from .vault_manager import VaultManager

class TrimPipeline:
    def __init__(self, env = None, workflow_data = None):
        self.env = env
        self.workflow_data = workflow_data
        self.model_list = workflow_data.get("model_list", [])
        self.id = workflow_data.get("id", 0)
        self.revision = workflow_data.get("revision", 0)
        self.vault = VaultManager(self.env)

    def run(self):
        response = {
            "command"    : "TrimPipeline",
            "attempted"  : len(self.model_list),
            "successful" : int(0),
            "active"     : [],
            "download"   : [],
            "vault"      : [],
            "failed"     : [],
            "purged"     : [],
            "excluded"   : [],
            "message"    : "Trim in progress."
        }

        print(f"{self.env.ico.get("SRCH",__class__)} {response["command"]} Evaluating {len(self.model_list)} workflow dependencies.).\n")
        print(self.env.ico.sep(1))
        for model_entry in self.model_list:
            print(f"{self.env.ico.get("ACT",__class__)} Evaluating dependency {model_entry["model_name"]}")
            self.env.ico.print_model_entry(model_entry=model_entry, prefix=f"        {self.env.ico.get("INFO")} ")

            active_fq_path = self.vault.get_active_fq_path(model_entry=model_entry)
            valid_vault_fq_path = self.vault.get_valid_vault_fq_path(model_entry=model_entry)
            #If not active or vaulted, trim automatically fails.
            if not active_fq_path:
                print(f"{self.env.ico.get('DONE',__class__)} '{model_entry['model_name']}' Not on active NVMe.")
                if not valid_vault_fq_path:
                    print(f"{self.env.ico.get('WRN',__class__)} '{model_entry['model_name']}' Not secured in Nanovault.")
                    response['failed'].append(model_entry['model_name'])
                    
                    print(self.env.ico.sep(2))
                    continue

            # Check to see if it's ALREADY in the NanoVault
            if valid_vault_fq_path:
                print(f"{self.env.ico.get('BOX',__class__)} '{model_entry['model_name']}' Secured in NanoVault.")
                valid_active_fq_path = self.vault.valid_active_fq_path(model_entry=model_entry)
                if valid_active_fq_path:
                    os.remove(valid_active_fq_path)
                    print(f"{self.env.ico.get('DONE',__class__)} Removed from active NVMe.")
                
                response['vault'].append(model_entry['model_name'])
                response['successful'] += 1
                print(self.env.ico.sep(2))
                continue

            # We have an active copy, but no vault file.
            print(f"{self.env.ico.get('ALRT',__class__)} '{model_entry['model_name']}' Not found in NanoVault.")
            print(f"{self.env.ico.get('INFO',__class__)} Securing in NanoVault.")
            if not self.vault.ingest_to_vault(model_entry=model_entry, validation_key="active", delete_source=True):
                print(f"{self.env.ico.get('ERR',__class__)} Unable to secure in NanoVault.")
                response["failed"].append(model_entry['model_name'])
                print(self.env.ico.sep(2))
                continue

            #Everything is good.
            response['successful'] += 1
            response['vault'].append(model_entry['model_name'])
            print(self.env.ico.sep(2))
            continue

        print(self.env.ico.sep(1))
        
        if not response['successful']:
            response['message'] = "Trim failed."
        elif response['successful'] != response['attempted']:
            response['message'] = "Trim completed with errors."
        else:
            response['message'] = "Trim successful."

        print(f"{self.env.ico.get('DONE',__class__)} {response['message']}")
        return response
