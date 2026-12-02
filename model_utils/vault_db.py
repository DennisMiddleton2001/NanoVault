import os
import sys
import json
import uuid
from datetime import datetime, date, time, timedelta

class VaultDatabase:
    def __init__(self, env=None):
        self.env = env
        self.vault_data = {}
        self.fast_hash = self.env.fast_hash
        vault_filename = ".vault.json"
        self.hash_type = "xxh128" if self.fast_hash else "sha256"
        self.vault_db_path = os.path.join(self.env.vault_dir, vault_filename)
        #if read fails, a new vault db will be created with default values.
        self.read_vault_db()

    def read_vault_db(self):
        try:
            with open(self.vault_db_path, "r") as f:
                    self.vault_data = json.load(f)
        except Exception as e:
            # If the vault db does not exist or is corrupted, initialize a new vault db with default values.
            self.set_vault_data({})
            if not self.write_vault_db():
                # If writing the new vault db fails, return False to indicate failure.
                return False
        return True

    def write_vault_db(self):
        try:
            with open(self.vault_db_path, "w") as f:
                json.dump(self.vault_data, f, indent=4)
        except Exception as e:
            print(f"{e}")
            return False
        return True

    def set_vault_data(self, vault_data):
        self.vault_data.update(
            {
                "vault_id": vault_data.get("vault_id", str(uuid.uuid4())),
                "vault_hash_type": vault_data.get("vault_hash_type", self.hash_type),
                "vault_created"  : vault_data.get("vault_created_dts", str(datetime.now())),
                "vault_updated"  : str(datetime.now()),
                "vault_sequence": vault_data.get("vault_sequence", 0),
            }
        )

    def update(self):
        self.vault_data["vault_sequence"] += 1
        self.vault_data["vault_updated"] = str(datetime.now())
        self.write_vault_db()

class SidecarFile:
    def __init__(
            self,
            env=None,
            model_entry=None,
            ):

        if not env or not model_entry:
            raise ValueError("Both 'env' and 'model_entry' parameters are required.")

        self.env = env
        self.vault = VaultDatabase(env=self.env)
        self.sidecar_info = None

        try:
            # Extract model_name to locate the sidecar file in the vault.
            # Handles both sparse queries ({"model_name": "..."}) and nested queries
            model_name = model_entry.get("model_name", None)
            if not model_name:
                raise ValueError("model_name is required in the query payload.")
                
            self.fq_vault_model_path = os.path.join(self.env.vault_dir, model_name)
            self.fq_sidecar_path = os.path.join(self.env.vault_dir, f'{model_name}.{self.vault.hash_type}')
            
            # Isolate inbound metadata
            inbound_model_entry = model_entry

            # Read sidecar and update, or instantiate new baseline
            if not self.read_sidecar_info():
                # If we can't read the sidecar, initialize a new sidecar_info structure
                self.sidecar_info = {
                    "vault_data": self.vault.vault_data,
                    "model_entry": inbound_model_entry,
                    "hash_value": None
                }

        except Exception as e:
            raise ValueError(f"Error occurred while processing sidecar file: {e}")

    def sidecar_exists(self):
        return True if os.path.exists(self.fq_sidecar_path) else False

    def model_exists(self):
        return os.path.exists(self.fq_vault_model_path) if True else False

    def set_model_entry(self, model_entry):
        if "model_entry" not in self.sidecar_info:
            self.sidecar_info["model_entry"] = {}
        self.sidecar_info["model_entry"].update(model_entry)

    def set_hash(self, hash_value):
        self.sidecar_info["hash_value"] = hash_value

    def get_hash(self):
        return self.sidecar_info.get("hash_value", None)

    def get_model_name(self):
        return self.sidecar_info.get("model_entry", {}).get("model_name", None)

    def match_hash(self, hash_value):
        return self.sidecar_info.get("hash_value") == hash_value

    def read_sidecar_info(self):
        try:
            with open(self.fq_sidecar_path, "r") as f:
                self.sidecar_info = json.load(f)
        except Exception:
            return False
        return True

    def delete_sidecar(self):
        if os.path.exists(self.fq_sidecar_path):
            os.remove(self.fq_sidecar_path)
            self.vault.update()

    def delete_model(self):
        if os.path.exists(self.fq_vault_model_path):
            os.remove(self.fq_vault_model_path)
            self.vault.update()

    def set_model_entry(self, model_entry):
        if "model_entry" not in self.sidecar_info:
            self.sidecar_info["model_entry"] = {}

        self.sidecar_info["model_entry"].update(model_entry)
        self.sidecar_info["model_entry"].pop("active_size", "0")
        self.sidecar_info["model_entry"].pop("vault_size", "0")
        
    def set_hash(self, hash_value):
        self.sidecar_info["hash_value"] = hash_value

    def get_hash(self):
        return self.sidecar_info.get("hash_value", None)

    def match_hash(self, hash_value):
        return self.sidecar_info.get("hash_value") == hash_value

    def read_sidecar_info(self):
        try:
            with open(self.fq_sidecar_path, "r") as f:
                self.sidecar_info = json.load(f)
        except Exception:
            return False
        
        return True

    def write_sidecar_info(self):
        try:
            with open(self.fq_sidecar_path, "w") as f:
                json.dump(self.sidecar_info, f, indent=4)
        except Exception:
            return False
        self.vault.update()
        return True
