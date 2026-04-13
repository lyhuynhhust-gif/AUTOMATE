"""
ProfileManager — Save, load, delete profiles and manage profile chains.
"""
import os
import json
import logging
import shutil
import base64
import io

logging.basicConfig(level=logging.INFO)

PROFILES_DIR = "profiles"
CHAIN_FILE = os.path.join(PROFILES_DIR, "_chain_config.json")


class ProfileManager:
    def __init__(self, profiles_dir="profiles"):
        self.profiles_dir = profiles_dir
        if not os.path.exists(self.profiles_dir):
            os.makedirs(self.profiles_dir)

    def set_profiles_dir(self, new_dir):
        """Update the base directory for profiles."""
        self.profiles_dir = new_dir
        if not os.path.exists(self.profiles_dir):
            os.makedirs(self.profiles_dir)

    def list_profiles(self):
        """Return list of profile names (without .json extension)."""
        if not os.path.exists(self.profiles_dir):
            return []
        files = [f.replace('.json', '') for f in os.listdir(self.profiles_dir)
                 if f.endswith('.json') and not f.startswith('_')]
        return sorted(files)

    def load_profile(self, name):
        """Load actions from a profile. Returns list of actions or None."""
        path = os.path.join(self.profiles_dir, f"{name}.json")
        if os.path.exists(path):
            # Attempt to read with utf-8-sig first (handles BOM), then fallback to latin-1
            try:
                with open(path, 'r', encoding='utf-8-sig') as f:
                    content = f.read()
                    if not content.strip():
                        return None
                    try:
                        data = json.loads(content)
                    except json.JSONDecodeError:
                        logging.debug(f"Invalid JSON in profile: {name}")
                        return None
            except UnicodeDecodeError:
                with open(path, 'r', encoding='latin-1') as f:
                    content = f.read()
                    if not content.strip():
                        return None
                    try:
                        data = json.loads(content)
                    except json.JSONDecodeError:
                        logging.debug(f"Invalid JSON in profile: {name}")
                        return None
            except Exception as e:
                logging.error(f"Failed to load profile {name}: {e}")
                return None
                
            return data.get("actions", data) if isinstance(data, dict) else data
        return None

    def save_profile(self, name, actions):
        """Save actions to a profile, extracting images to a sidecar folder."""
        # 1. Create/Clear image folder
        img_dir = os.path.join(self.profiles_dir, f"{name}_images")
        if not os.path.exists(img_dir):
            os.makedirs(img_dir)

        # 2. Extract and save images
        processed_actions = []
        for i, action in enumerate(actions):
            new_action = action.copy()
            step_num = i + 1
            atype = action.get('type', 'step')
            
            # Identify image keys
            img_keys = ['thumbnail_base64', 'image_b64', 'image_base64']
            
            for key in img_keys:
                if key in new_action and new_action[key] and len(str(new_action[key])) > 100:
                    try:
                        b64_data = new_action[key]
                        # Remove header if present
                        if ',' in b64_data:
                            b64_data = b64_data.split(',')[1]
                        
                        img_filename = f"Step_{step_num:02d}_{atype}.png"
                        img_path = os.path.join(img_dir, img_filename)
                        
                        # Save to PNG
                        with open(img_path, "wb") as f:
                            f.write(base64.b64decode(b64_data))
                        
                        # Store relative path in JSON, remove heavy Base64
                        new_action['image_path'] = os.path.join(f"{name}_images", img_filename)
                        del new_action[key]
                        logging.debug(f"Saved image for step {step_num} to {img_path}")
                    except Exception as e:
                        logging.error(f"Failed to save image for step {step_num}: {e}")

            processed_actions.append(new_action)

        # 3. Save JSON
        path = os.path.join(self.profiles_dir, f"{name}.json")
        data = {
            "name": name,
            "actions": processed_actions
        }
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        logging.info(f"Profile saved: {name} ({len(actions)} actions). Images in {img_dir}")

    def delete_profile(self, name):
        """Delete a profile file and its associated images."""
        path = os.path.join(self.profiles_dir, f"{name}.json")
        if os.path.exists(path):
            os.remove(path)
            logging.info(f"Profile JSON deleted: {name}")

        # Delete image folder
        img_dir = os.path.join(self.profiles_dir, f"{name}_images")
        if os.path.exists(img_dir):
            try:
                shutil.rmtree(img_dir)
                logging.info(f"Image folder deleted: {img_dir}")
            except Exception as e:
                logging.error(f"Failed to delete image folder {img_dir}: {e}")

    # ── Profile Chaining Persistence ────────────────────────────
    def save_chain_to_file(self, file_path, chain_items):
        """Save a specific chain configuration to a file."""
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(chain_items, f, indent=4)
        logging.info(f"Chain saved to: {file_path}")

    def load_chain_from_file(self, file_path):
        """Load a chain configuration from a file."""
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8-sig') as f:
                    return json.load(f)
            except:
                return []
        return []
