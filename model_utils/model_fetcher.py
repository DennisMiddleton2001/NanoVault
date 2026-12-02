import os
import subprocess
from urllib.parse import urlparse

# Manages multi-connection network operations.
class ModelFetcher:
    def __init__(self, env = None):
        self.env = env

    # Download model to a cache folder defined by 'environement.json'.
    def download_to_cache(self, model_entry=None):

        download_file_path = os.path.join(self.env.staging_cache, model_entry["model_name"])

        url = model_entry.get("model_url", None)

        if not url or not len(url):
            return None

        print(f"{self.env.ico.get('COMM',__class__)} Starting download.")
        
        # Extract the network location (domain) from the full URL string
        parsed_url = urlparse(url=url)
        domain = parsed_url.netloc
        wget_cmd = ["wget", "-c", "-q", "--show-progress", "--progress=bar:force:noscroll", "-O", download_file_path]
        
        match domain:
            case "huggingface.co":
                if len(self.env.hf_token) > 8:
                    print(f"{self.env.ico.get('KEY',__class__)} HF URL detected. Injecting Authorization header '{self.env.hf_token[:10]}...'")
                    wget_cmd.append(f"--header=Authorization: Bearer {self.env.hf_token}")
            case "civitai.com":
                if len(self.env.civitai_token) > 8:
                    print(f"{self.env.ico.get('KEY',__class__)} CivitAI URL detected. Injecting Authorization header '{self.env.hf_token[:10]}...'")
                    wget_cmd.append(f"--header=Authorization: Bearer {self.env.civitai_token}")

        wget_cmd.append(url)

        try:
            print(self.env.ico.sep(4))
            print(f"{self.env.ico.get('COMM',__class__)} COMMAND: {wget_cmd}.")
            print(self.env.ico.sep(4))
            subprocess_error = subprocess.run(wget_cmd, check=True)
        except Exception as e:
            print(f"MODEL    : {model_name}")
            print(f"DIRECTORY: {target_dir}")
            print(f"URL      : {url}")
            print(f"ERROR    : Subprocess Error: {e.args}")
            download_file_path = None
        print(self.env.ico.sep(3))
        
        return download_file_path
