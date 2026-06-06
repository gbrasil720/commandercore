import ctypes
import json
import os
import sys
import threading
import time

try:
    from .os_interop import OSInterop
except ImportError:
    from os_interop import OSInterop


class WatchdogDaemon:
    """
    Motor de automação (Daemon) que escuta eventos do Windows (WMI) para detetar
    quando um executável é iniciado e aplicar as regras de afinidade/prioridade
    automaticamente de acordo com o arquivo profiles.json.
    """

    def __init__(self):
        self.running = False
        self.profiles = {}

        self.app_data_dir = os.path.join(os.getenv("APPDATA"), "CoreCommander")
        self.config_path = os.path.join(self.app_data_dir, "profiles.json")

        self._ensure_config_exists()
        self.load_profiles()

    def _ensure_config_exists(self):
        """Cria a pasta e um arquivo de configuração padrão se não existir."""
        if not os.path.exists(self.app_data_dir):
            os.makedirs(self.app_data_dir)

        if not os.path.exists(self.config_path):
            default_config = {
                "profiles": [
                    {
                        "executable_name": "notepad.exe",
                        "type": "BACKGROUND",
                        "priority_class": "BELOW_NORMAL",
                        "allowed_cores": [0],
                        "auto_apply": True,
                    },
                    {
                        "executable_name": "calc.exe",
                        "type": "VIP",
                        "priority_class": "HIGH",
                        "allowed_cores": [1, 2, 3],
                        "auto_apply": True,
                    },
                ]
            }
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(default_config, f, indent=4)
            print(f"[Watchdog] Arquivo de perfis padrão criado em: {self.config_path}")

    def load_profiles(self):
        """Carrega as regras do arquivo JSON para a memória RAM (Dicionário)."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.profiles = {}
            for profile in data.get("profiles", []):
                name_key = profile["executable_name"].lower()
                self.profiles[name_key] = profile

            print(f"[Watchdog] Perfis carregados: {len(self.profiles)} regras ativas.")
        except Exception as e:
            print(f"[Watchdog] Erro ao carregar perfis: {e}")

    def start(self):
        """Inicia a escuta de eventos do Windows numa Thread separada."""
        if self.running:
            return
        self.running = True

        threading.Thread(target=self._listener_loop, daemon=True).start()
        print("[Watchdog] Iniciado e a escutar eventos WMI em segundo plano...")

    def stop(self):
        """Para o motor de automação."""
        self.running = False
        print("[Watchdog] Parando motor de automação...")

    def _listener_loop(self):
        """O Loop central que fica à espera que o Windows dispare o evento Win32_ProcessStartTrace"""

        import pythoncom  
        import wmi        

        pythoncom.CoInitialize()

        try:
            c = wmi.WMI()
            try:
                watcher = c.Win32_ProcessStartTrace.watch_for()
            except wmi.x_wmi as wmi_err:
                if "Acesso negado" in str(wmi_err) or "-2147217405" in str(wmi_err):
                    print("\n[ERRO CRÍTICO] ACESSO NEGADO PELO KERNEL DO WINDOWS!")
                    print(
                        "Para monitorizar a criação de processos, o software precisa de privilégios de Administrador."
                    )
                    self.running = False
                    return
                raise

            while self.running:
                try:
                    event = watcher(timeout_ms=1000)

                    if event:
                        process_name = event.ProcessName.lower()
                        pid = int(event.ProcessID)

                        if process_name in self.profiles:
                            rule = self.profiles[process_name]
                            if rule.get("auto_apply", False):
                                threading.Thread(
                                    target=self._apply_rules,
                                    args=(process_name, pid, rule),
                                    daemon=True,
                                ).start()

                except wmi.x_wmi_timed_out:
                    continue

        except Exception as e:
            print(f"[Watchdog] Erro crítico no loop WMI: {e}")
        finally:
            pythoncom.CoUninitialize()

    def _apply_rules(self, process_name, pid, rule):
        """Aplica fisicamente as regras através da nossa classe OSInterop."""
        time.sleep(0.5)

        print(f"\n[Watchdog] 🎯 ALVO DETECTADO: {process_name} (PID: {pid})")

        allowed_cores = rule.get("allowed_cores")
        if allowed_cores:
            status, msg = OSInterop.set_process_affinity(pid, allowed_cores)
            print(f"   ↳ Afinidade: {'[OK]' if status else '[ERRO]'} {msg}")

        priority_class = rule.get("priority_class")
        if priority_class:
            status_prio, msg_prio = OSInterop.set_process_priority(pid, priority_class)
            print(f"   ↳ Prioridade: {'[OK]' if status_prio else '[ERRO]'} {msg_prio}")


def is_admin():
    """Verifica se o script atual tem direitos de Administrador."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False


if __name__ == "__main__":
    if not is_admin():
        print("[Sistema] Privilégios de Administrador não detetados.")
        print("[Sistema] A invocar o UAC do Windows para elevação de privilégios...")

        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )

        sys.exit()

    daemon = WatchdogDaemon()
    daemon.start()

    print("\n" + "=" * 60)
    print("TESTE DE AUTOMAÇÃO (WATCHDOG)")
    print("=" * 60)
    print("1. O Watchdog está a rodar invisível.")
    print("2. Abre um 'Bloco de Notas' (notepad.exe) manualmente no teu PC.")
    print("3. O código deverá detetar instantaneamente e confiná-lo ao Core 0.")
    print("4. Pressiona Ctrl+C no terminal para encerrar o teste.")
    print("=" * 60 + "\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        daemon.stop()
        print("Teste encerrado.")
