import json
import os


class ConfigManager:
    """
    Gestor de configurações e perfis. Padrão Singleton.
    Responsável exclusivo por ler e guardar regras no ficheiro profiles.json.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigManager, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self.app_data_dir = os.path.join(os.getenv("APPDATA"), "CoreCommander")
        self.config_path = os.path.join(self.app_data_dir, "profiles.json")
        self.profiles = []
        self.ensure_config_exists()
        self.load()

    def ensure_config_exists(self):
        if not os.path.exists(self.app_data_dir):
            os.makedirs(self.app_data_dir)

        if not os.path.exists(self.config_path):
            # Cria um ficheiro vazio padrão se for a primeira vez
            default_config = {"profiles": []}
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(default_config, f, indent=4)

    def load(self):
        """Lê os perfis do disco para a memória."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.profiles = data.get("profiles", [])
        except Exception as e:
            print(f"[ConfigManager] Erro ao carregar profiles.json: {e}")
            self.profiles = []

    def save(self):
        """Guarda a lista atual de perfis no disco."""
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump({"profiles": self.profiles}, f, indent=4)
        except Exception as e:
            print(f"[ConfigManager] Erro ao guardar profiles.json: {e}")

    def add_or_update_profile(
        self, executable_name, p_type, priority_class, allowed_cores, auto_apply
    ):
        """Adiciona uma nova regra ou atualiza uma existente baseada no nome do executável."""
        new_profile = {
            "executable_name": executable_name.lower(),
            "type": p_type,
            "priority_class": priority_class,
            "allowed_cores": allowed_cores,
            "auto_apply": auto_apply,
        }

        # Procura se já existe e atualiza
        for i, profile in enumerate(self.profiles):
            if profile["executable_name"] == executable_name.lower():
                self.profiles[i] = new_profile
                self.save()
                return

        self.profiles.append(new_profile)
        self.save()

    def get_profile(self, executable_name):
        """Retorna as regras de um executável específico, se existirem."""
        for profile in self.profiles:
            if profile["executable_name"] == executable_name.lower():
                return profile
        return None

    def remove_profile(self, executable_name: str):
        """Remove o perfil de um executável."""
        self.profiles = [
            p for p in self.profiles
            if p["executable_name"] != executable_name.lower()
        ]
        self.save()
