import os
import sys
import json
from pathlib import Path
import platform

from .banner_gen import Banner
from .log_icons import LogIcons

class EnvironmentConfig:
    """Manages system paths, environment states, and API credentials."""
    def __init__(self, env_path = "config.json", banner=False, version=None):
        config_error = False
        self.version = version
        self.ico = LogIcons()
        self.env_path = env_path

        json_path = os.path.expanduser(os.path.join(".",env_path))
        try:
            self.env_path = env_path
            env = self.get_config()
            paths = env.get("paths")
            self.comfy_ui_root = os.path.expanduser(paths.get('comfy_ui_root'))
            self.active_root   = os.path.expanduser(os.path.join(self.comfy_ui_root, 'models'))
            self.staging_cache = os.path.expanduser(paths.get('staging_cache'))
            self.vault_dir     = os.path.expanduser(paths.get('vault_dir'))
            self.fast_hash = env.get('fast_hash')
            self.sidecar_ext = ".xxh128" if self.fast_hash else ".sha256"

            tokens = env.get("tokens") or {}

            # Check JSON first; if missing, empty string, or None, fall back to environment variables
            self.hf_token = (
                tokens.get("hf_token")
                or os.environ.get("HF_TOKEN")
                or os.environ.get("HUGGING_FACE_HUB_TOKEN")
            )

            self.civitai_token = (
                tokens.get("civitai_token")
                or os.environ.get("CIVITAI_TOKEN")
                or os.environ.get("CIVITAI_API_KEY")
            )

            self.immutable = env.get('exclude_from_purge')

        except Exception as e:
            #if something is wrong with JSON, point out the line number.
            print(f"{self.ico.get('ERR')} - ERROR: {self.env_path}\n{e}")

        # Automatically create the directory (and any necessary parent directories) if it's missing
        pc = Path(self.staging_cache)
        pv = Path(self.vault_dir)

    def get_config(self, env_path=None):
        default_env = None
        if env_path is not None:
            self.env_path = env_path
        try:
            with open(self.env_path, "r", encoding="utf-8") as f:
                env = json.load(f)
        except Exception as e:
            print(f"{self.ico.get('ERR')} ComfyUI     : {self.env_path} - {e.args}")

            default_env = {
                "application": "NanoVault",
                "version" : self.version,
                "paths": {
                    "comfy_ui_root": "",
                    "vault_dir": "",
                    "staging_cache": ""
                },
                "fast_hash": True,
                "tokens": {},
                "exclude_from_purge": []
            }

            print(f"{self.ico.get('WRN')} Writing empty 'config.json'")
            try:
                with open(self.env_path, "w", encoding="utf-8") as f:
                    json.dump(default_env, f, indent=2)
                env = default_env
            except Exception as e:
                print(e)

        #Upgrade version if we notice it's out of date.
        if env.get("version", None) != self.version:
            env.update({"version" : self.version})
            try:
                with open(self.env_path,"w") as f:
                    json.dump(env, f, indent=2)
            except Exception as e:
                print(f"Unable to update '{self.env_path}' - {e.args}")

        return env

    def set_config(
        self,
        comfy_root,
        vault_dir,
        staging_cache,
        fast_hash=True,
        tokens=None,
        exclude_from_purge=None,
    ):
        if tokens is None:
            tokens = {}
        if exclude_from_purge is None:
            exclude_from_purge = []

        config = {
            "application": "NanoVault",
            "version": self.version,
            "paths": {
                "comfy_ui_root": comfy_root,
                "vault_dir": vault_dir,
                "staging_cache": staging_cache,
            },
            "fast_hash": fast_hash,
            "tokens": tokens,
            "exclude_from_purge": exclude_from_purge,
        }

        with open(self.env_path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)

        return config

    def print_config(self):
        print(f"\nNanoVault Configuration (v.{self.version})")
        
        print(self.ico.sep(0))
        print(f"CONFIG : '{self.env_path}'\n")
        config_error = False
        if os.path.exists(self.comfy_ui_root):
            print(f"{self.ico.get('FOLD')} ComfyUI    : {self.comfy_ui_root}")
        else:
            print(f"{self.ico.get('ERR')} ComfyUI     : {self.comfy_ui_root} - does not exist.")
            config_error = True

        if os.path.exists(self.active_root):
            print(f"{self.ico.get('FOLD')} Models    : {self.active_root}")
        else:
            print(f"{self.ico.get('ERR')} Models    : {self.active_root} - does not exist.")
            config_error = True

        if os.path.exists(self.vault_dir):
            print(f"{self.ico.get('FOLD')} NanoVault : {self.vault_dir}")
        else:
            print(f"{self.ico.get('ERR')} NanoVault : {self.vault_dir} - does not exist.")
            config_error = True

        if os.path.exists(self.staging_cache):
            print(f"{self.ico.get('FOLD')} Staging   : {self.staging_cache}")
        else:
            print(f"{self.ico.get('ERR')} Staging   : {self.staging_cache} - does not exist")
            config_error = True

        hash_type = self.sidecar_ext

        print("")
        print(f"{self.ico.get('KEY')} HASH_TYPE      : {hash_type}")                        
        print(f"{self.ico.get('KEY')} HF_TOKEN       : {self.hf_token[:10] if self.hf_token else 'Not Set'}...")
        print(f"{self.ico.get('KEY')} CIVITAI_TOKEN  : {self.civitai_token[:10] if self.civitai_token else 'Not Set'}...\n")
        
        if len(self.immutable):
            print(f"{self.ico.get('LIGHT')} Locked From Purge")
            print(self.ico.sep(3, 40))
            for m in self.immutable:
                print(f"{self.ico.get('LOCK')}    {m}")

        print(self.ico.sep(0))
        if config_error:
            print(f"{self.ico.get('ERR')} Unable to continue - check {self.env_path}.")
            return False

        return True

