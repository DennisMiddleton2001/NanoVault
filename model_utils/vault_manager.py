import os
import sys
import json
import hashlib
import xxhash
import shutil
from pathlib import Path
from .load_model import LoadModel
from .vault_db import SidecarFile

class VaultManager:
    
    def __init__(self, env = None):
        self.env = env
        self.vault_check_online()
        
    def clean(self, path):
        return path.strip(' \t\n\r"\'')

    def get_fq_vault_path(self, model_entry=None):
        return self.clean(os.path.join(self.env.vault_dir, model_entry["model_name"]))

    def vault_check_online(self):
        if not os.path.exists(self.env.vault_dir):
            print(f"{self.env.ico.get('ERR',__class__)} NanoVault directory '{self.env.vault_dir}' does not exist. Check storage and config.json for correct path.")
            return False

        if not os.access(self.env.vault_dir, os.W_OK):
            print(f"{self.env.ico.get('ERR',__class__)} NanoVault directory '{self.env.vault_dir}' is not accessible.")
            return False

        return True

    def parse_active_path(self, fq_path):
        idx = len(self.env.active_root)
        fq = Path(self.clean(fq_path[idx+1:]))
        ext = fq.suffix
        file = fq.name
        folder = fq.parent
        return f'{folder}', f'{file}', f'{ext}'

    def get_active_fq_path(self, model_entry=None):
        return self.clean(os.path.join(self.env.active_root, model_entry["model_path"], model_entry["model_name"]))

    def get_staging_fq_path(self, model_entry=None):
        return self.clean(os.path.join(self.env.staging_cache, model_entry["model_name"]))

    def _get_hasher(self):
        """Returns the appropriate hasher instance based on fast_hash configuration."""
        return xxhash.xxh128() if self.env.fast_hash else hashlib.sha256()

    def calculate_xxh_hash(self, model_fq_path, chunk_size=8388608):
        hash_method = xxhash.xxh128()
        with open(model_fq_path, 'rb') as f:
            while chunk := f.read(chunk_size):
                hash_method.update(chunk)
        return hash_method.hexdigest()

    def calculate_sha_hash(self, model_fq_path, chunk_size=4096*1024):
        hash_method = hashlib.sha256()
        with open(model_fq_path, "rb") as f:
            for chunk in iter(lambda: f.read(chunk_size), b""):
                hash_method.update(chunk)
        return hash_method.hexdigest()

    def calculate_hash(self, model_fq_path):
        return self.calculate_xxh_hash(model_fq_path) if self.env.fast_hash else self.calculate_sha_hash(model_fq_path)

    def get_vault_hash(self, model_entry=None):
        return SidecarFile(env=self.env, model_entry=model_entry).get_hash()

    def set_vault_hash(self, model_entry=None, hash=None):
        sc = SidecarFile(
                    vault_path = self.env.vault_dir,
                    query_data = {"model_name" : model_name},
                    fast_hash  = self.env.fast_hash
                    )

        if hash:
            sc.set_hash(hash)

        return True if hash and sc.write_sidecar_info() else False

    def robust_copy_and_verify(self, src_path, dst_path, chunk_size=8388608):
        src_hasher = self._get_hasher()
        tmp_dst_path = f"{dst_path}.tmp"

        # 1. Stream copy to .tmp and calculate source hash concurrently
        try:
            # Ensure destination directory exists
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)

            with open(src_path, 'rb') as fsrc, open(tmp_dst_path, 'wb') as fdst:
                while chunk := fsrc.read(chunk_size):
                    src_hasher.update(chunk)
                    fdst.write(chunk)
                fdst.flush()
                os.fsync(fdst.fileno())
        except Exception as e:
            print(f"{self.env.ico.get('ERR', __class__)} Transfer failed during write: {e}")
            if os.path.exists(tmp_dst_path):
                try:
                    os.remove(tmp_dst_path)
                except Exception:
                    pass
            return False, None, None

        source_digest = src_hasher.hexdigest()

        # 2. Independent read-back pass over .tmp destination to verify physical media
        dst_hasher = self._get_hasher()
        try:
            with open(tmp_dst_path, 'rb') as fdst:
                while chunk := fdst.read(chunk_size):
                    dst_hasher.update(chunk)
        except Exception as e:
            print(f"{self.env.ico.get('ERR', __class__)} Transfer failed during readback: {e}")
            if os.path.exists(tmp_dst_path):
                try:
                    os.remove(tmp_dst_path)
                except Exception:
                    pass
            return False, source_digest, None

        dest_digest = dst_hasher.hexdigest()
        is_valid = (source_digest == dest_digest)

        # 3. Rename on success, purge on failure
        if is_valid:
            try:
                # Remove existing file if replacing an active/corrupted file
                if os.path.exists(dst_path):
                    os.remove(dst_path)
                os.rename(tmp_dst_path, dst_path)
            except Exception as e:
                print(f"{self.env.ico.get('ERR', __class__)} Failed to finalize file rename: {e}")
                if os.path.exists(tmp_dst_path):
                    try:
                        os.remove(tmp_dst_path)
                    except Exception:
                        pass
                return False, source_digest, dest_digest
        else:
            if os.path.exists(tmp_dst_path):
                try:
                    os.remove(tmp_dst_path)
                except Exception:
                    pass

        return is_valid, source_digest, dest_digest

    def get_sizes(self, model_entry=None):
        # Stale models are not counted if they're not vaulted properly.
        fq_vault_path = self.get_valid_vault_fq_path(model_entry=model_entry)
        vault_size = os.path.getsize(fq_vault_path) if fq_vault_path else 0

        active_fq_path = self.get_active_fq_path(model_entry=model_entry)
        active_size = os.path.getsize(active_fq_path) if os.path.exists(active_fq_path) else 0
        
        return {"active_size" : active_size, "vault_size" : vault_size}
        
    def validate_file_structure(self, model_entry=None,validation_key=None):
        temp_model_entry = LoadModel(self.env, model_entry=model_entry, validation_key=validation_key).analyze()
        sizes = self.get_sizes(model_entry=model_entry)
        model_entry.update(temp_model_entry)
        model_entry.update({'active_size' : sizes["active_size"]})
        model_entry.update({'vault_size' : sizes["vault_size"]})
        return model_entry
    
    def valid_active_fq_path(self, model_entry=None):
        active_fq_path = self.get_active_fq_path(model_entry)
        if not os.path.exists(active_fq_path):
            return None

        return active_fq_path

    def get_valid_vault_fq_path(self, model_entry=None):
        fq_vault_path = self.get_fq_vault_path(model_entry=model_entry)
        sc = SidecarFile(
            env=self.env,
            model_entry=model_entry
            )
        
        if not os.path.exists(sc.fq_vault_model_path) or not sc.get_hash():
            return None

        return fq_vault_path

    def free_vault_file(self, model_entry=None):
        vault_fq_path = self.get_fq_vault_path(model_entry=model_entry)
        try:            
            sc = SidecarFile(
                    env=self.env,
                    model_entry=model_entry)
            sc.delete_sidecar()
            sc.delete_model()
        except Exception:
            pass

    def ingest_to_vault(self, model_entry=None, workflow_entry=None, delete_source=True):
        self.workflow_entry = workflow_entry
        model_path = model_entry.get("model_path")
        model_name = model_entry.get("model_name")
        node_type  = model_entry.get("node_type", "UNKNOWN")
        model_url  = model_entry.get("model_url", "")
        
        print(f"{self.env.ico.get('ACT',__class__)} Validating tensor data.")
        loaded_model = self.validate_file_structure(model_entry=model_entry, validation_key="active")
        if not loaded_model['valid']:
            #Try download cache as second choice.
            loaded_model = self.validate_file_structure(model_entry=model_entry, validation_key="download")
            if not loaded_model['valid']:
                print(f"{self.env.ico.get('ERR',__class__)} {loaded_model['error']}.")
                return False

        # fq_path was added by LoadModel based on valid model path.
        # This is ALWAYS the source fq_path.
        source_fq_path = loaded_model["fq_path"]
        dest_fq_path = self.get_fq_vault_path(model_entry=loaded_model)

        transfer_action = "Moving" if delete_source else "Copying"
        print(f"{self.env.ico.get('ACT',__class__)} {transfer_action} to NanoVault with live hash & fsync.")

        # Stream, fsync, read-back verify
        success, source_hash, vault_hash = self.robust_copy_and_verify(source_fq_path, dest_fq_path)
        if not success:
            print(f"{self.env.ico.get('ERR',__class__)} File transfer failed. Check disk space and permissions.")
            return False

        print(f"{self.env.ico.get('KEY',__class__)} Active file hash [{source_hash}].")
        print(f"{self.env.ico.get('KEY',__class__)} Vaulted file hash [{vault_hash}].")

        sc = SidecarFile(env=self.env, model_entry=model_entry)
        sc.set_hash(source_hash)
        
        if not sc.match_hash(vault_hash):
            print(f"{self.env.ico.get('ERR',__class__)} File corrupted during transfer or storage write failed.")
            return False
        sc.write_sidecar_info()

        # If move was requested, wipe the verified source file
        if delete_source:
            try:
                os.remove(source_fq_path)
            except Exception as e:
                print(f"{self.env.ico.get('WRN',__class__)} Could not remove source file after move: {e}")

        print(f"{self.env.ico.get('ACT',__class__)} Writing NanoVault metadata.")
                
        print(f"{self.env.ico.get('BOX',__class__)} File secured in NanoVault.")
        return True

    def deploy_from_vault(self, model_entry):
        vault_fq_path = self.get_valid_vault_fq_path(model_entry)
        if not vault_fq_path:
            print(f"{self.env.ico.get('ERR',__class__)} Vault file does not exist or metadata is corrupt")
            return False

        sc = SidecarFile(
                env=self.env,
                model_entry=model_entry)
        
        if not sc.get_hash():
            print(f"{self.env.ico.get('WRN',__class__)} Vault entry for model cannot be verified.")
            return False

        active_path = self.get_active_fq_path(model_entry=model_entry)
        print(f"{self.env.ico.get('BOX',__class__)} Retrieving from NanoVault.")

        # Stream write to active folder, fsync, read-back verify
        success, vault_hash, active_hash = self.robust_copy_and_verify(vault_fq_path, active_path)
        
        
        print(f"{self.env.ico.get('KEY',__class__)} [{sc.get_hash()}] NanoVault sidecar hash.")
        print(f"{self.env.ico.get('KEY',__class__)} [{active_hash}] '{os.path.join(model_entry["model_path"], model_entry["model_name"])}' active hash.")

        if not success or not sc.match_hash(active_hash):
            print(f"{self.env.ico.get('WRN',__class__)} Hash mismatch. Deleting active file.")
            if os.path.exists(active_path):
                try:
                    os.remove(active_path)
                except Exception:
                    pass
            return False

        if not self.valid_active_fq_path(model_entry=model_entry):
            print(f"{self.env.ico.get('ERR',__class__)} An error occurred during deployment.")
            return False

        print(f"{self.env.ico.get('DONE',__class__)} Hash confirmed.")
        return True

    def deploy_from_cache(self, model_entry):
        active_path = self.get_active_fq_path(model_entry=model_entry)
        staging_fq_path = self.get_staging_fq_path(model_entry=model_entry)

        if not os.path.exists(staging_fq_path):
            print(f"{self.env.ico.get('ERR',__class__)} File not found in cache.")
            return False

        print(f"{self.env.ico.get('BOX',__class__)} Spot deployment.")
        loaded_model = self.validate_file_structure(model_entry=model_entry, validation_key="download")
        if not loaded_model['valid']:
            print(f"{self.env.ico.get('ERR',__class__)} {loaded_model['error']}..")
            try:
                os.remove(staging_fq_path)
            except Exception:
                pass
            return False
        print(f"{self.env.ico.get('ACT',__class__)} File structure validated.")

        # Stream move from cache to active storage with read-back verification
        print(f"{self.env.ico.get('ACT',__class__)} Moving to active storage.")
        success, staged_hash, active_hash = self.robust_copy_and_verify(staging_fq_path, active_path)
        
        print(f"{self.env.ico.get('KEY',__class__)} [{staged_hash}] Staging file hash.")
        print(f"{self.env.ico.get('KEY',__class__)} [{active_hash}] Active storage hash.")

        if not success or staged_hash != active_hash:
            print(f"{self.env.ico.get('WRN',__class__)} Hash mismatch during spot deployment.")
            return False

        # Clean staging source file
        try:
            os.remove(staging_fq_path)
        except Exception:
            pass

        print(f"{self.env.ico.get('DONE',__class__)} Hash confirmed.")
        return True

    def rebuild_vault(self, workflows_data=None, force=False):
        print(f"{self.env.ico.get('ACT',__class__)} Starting vault metadata rebuild.")
        vault_dir = self.env.vault_dir

        reply = {
            "total"         : int(0),
            "rebuilt_count" : int(0),
            "failed_count"  : int(0),
            "rebuilt"       : [],
            "failed"        : [],
            "message"       : "Rebuild in progress."
        }
        
        # 1. Iterate through each workflow from the enumerator
        touched_models = list()
        for wf in workflows_data:
            workflow_entry = {
                "workflow_id"    : wf.get("workflow_id"),
                "revision"       : wf.get("revision", 0),
                "workflow_names" : [wf.get("name", "Unknown_Workflow")]
            }

            model_list = wf.get("models", [])
            print(f"{self.env.ico.get("INFO",__class__)} Analyzing {len(model_list)} models in '{wf.get('name')}'")
            print(self.env.ico.sep(3))

            # 2. Iterate through every model attached to this workflow
            for model in model_list:
                model_name = model.get("model_name")
                if not os.path.exists(self.get_fq_vault_path(model_entry=model)):
                    continue

                touched = False

                sc = SidecarFile(env=self.env, model_entry=model)
                touched = True if sc.get_model_name() in touched_models else False
                if touched:
                    continue

                print(f"{self.env.ico.get('ACT',__class__)} Checking '{model_name}'")
                sc.set_hash(None)
                vault_hash = sc.get_hash()
                print(f"{self.env.ico.get('KEY',__class__)} [{vault_hash}] Sidecar hash.")

                loaded_model = LoadModel(self.env, model_entry=model, validation_key="vault").analyze()
                if loaded_model["valid"]:
                    print(f"{self.env.ico.get('DONE',__class__)} Vault file structure valid.")
                else:
                    print(f"{self.env.ico.get('DONE',__class__)} Invalid file structure.")
                    if loaded_model["error"].find("CONTINUE_DOWNLOAD") != -1:
                        print(f"{self.env.ico.get('LIGHT',__class__)} Truncated file. Move to download cache folder to finish download.")
                        # Prevent vault from deploying it.
                        sc.delete_sidecar()
                        print(self.env.ico.sep(4, 20))
                        vault_hash = None
                    else:
                        #This model file will still exist, but the vault won't use it.
                        print(f"{self.env.ico.get('LIGHT',__class__)} Removing sidecar for corrupted model '{model_name}'")
                        sc.delete_sidecar()
                        print(self.env.ico.sep(4, 20))
                        vault_hash = None
                #
                # Multiple workflows may contain this model. If we touched it, 
                # the hash was created during this run.
                #
                if touched and vault_hash:
                    # Skip this file since it has been processed during this run.
                    print(f"{self.env.ico.get('BOX',__class__)} [{vault_hash}] Hash found in vault. Skipping calculation.")
                else:
                    # Otherwise, calculate and add it.
                    print(f"{self.env.ico.get('KEY',__class__)} Performing hash calculation.")
                    vault_hash = self.calculate_hash(self.get_fq_vault_path(model_entry=model))
                    print(f"{self.env.ico.get('ACT',__class__)} [{vault_hash}] Checking existing sidecar hash.")

                # Update sidecar hash and add to touched file list.
                if vault_hash and not touched:
                    sc.set_hash(vault_hash)
                    sc.write_sidecar_info()
                    touched_models.append(sc.get_model_name())
                    print(f"{self.env.ico.get('BOX',__class__)} {"Rebuilt sidecar" if vault_hash else "Failed to rebuild"}: {model_name}")
                    print(self.env.ico.sep(4, 20))

                if not touched:
                    reply["rebuilt" if vault_hash else "failed"].append(
                            {
                                "model_name" : model_name,
                                "hash_value" : vault_hash,
                                "rebuilt"    : True if vault_hash else False
                            }
                    )

        reply["failed_count"] = len(reply["failed"])
        reply["rebuilt_count"] = len(reply["rebuilt"])

        if reply["failed_count"]:
            reply["message"] = f"Vault '{vault_dir}' rebuild completed with {reply["failed_count"]} errors."
        else:
            reply["message"] = f"Vault '{vault_dir}' rebuild completed."

        print(f"{self.env.ico.get('DONE',__class__)} {reply['message']}")
        #Optional move of unvaulted files to download cache.
        
        return reply

    def gc_vault(self):

        target_dir = self.env.vault_dir
        moved_files = list()
        print(f"{self.env.ico.get('BOX',__class__)} Pruning unreferenced vault files to download cache.")
        for root, _, files in os.walk(target_dir):
            for file in files:
                ext = Path(file).suffix
                # Don't nuke the vault db file or sidecar files.
                if file[0] == '.' or ext == self.env.sidecar_ext:
                    continue
                sc = SidecarFile(env=self.env, model_entry={"model_name": file})
                
                if not sc.get_hash():
                    print(f"{self.env.ico.get('BOX',__class__)} {file} - No valid vault metadata found.")
                    src_fq_path = os.path.join(root,file)
                    dst_fq_path = os.path.join(self.env.staging_cache, file)
                    dst_tmp_path = f"{dst_fq_path}.tmp"
                    # Robust copy with hash verification.
                    
                    print(f"{self.env.ico.get('BOX',__class__)} Moving to '{self.env.staging_cache}'.")
                    success, src_hash, dst_hash = self.robust_copy_and_verify(src_path=src_fq_path, dst_path=dst_tmp_path)
                    if success and src_hash == dst_hash:
                        os.rename(src=dst_tmp_path, dst=dst_fq_path)
                        os.remove(src_fq_path)
                        moved_files.append(file)
                        print(f"{self.env.ico.get('BOX',__class__)} Success!")
                    else:
                        print(f"{self.env.ico.get('ERR',__class__)} Failed to move file.")

        return {
                    "Pipeline": "VaultGarbageCollection",
                    "destination_path": self.env.staging_cache,
                    "count": len(moved_files),            
                    "moved_to_downloads": moved_files
                }

    def audit_model(self, model_name=None, workflows_data=None):
        reply = {
            "model_name" : model_name,
            "reference_count" : int(0),
            "workflows"  : []
        }

        for wf in workflows_data:
            for model in wf.get("models", []):
                if model.get("model_name") == model_name:
                    print(f"{self.env.ico.get('ACT',__class__)} Found '{model_name}' in workflow '{wf.get('name')}'")
                    reply["workflows"].append(wf)
                    reply["reference_count"] = len(reply["workflows"])

        if not workflows_data or not len(workflows_data) or not model_name or not len(model_name):
            return reply

        return reply


