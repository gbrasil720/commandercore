import datetime
import os


class Logger:
    """
    Sistema centralizado de Logs.
    Imprime mensagens no terminal e guarda-as num ficheiro de texto para auditoria.
    """

    def __init__(self):
        self.log_dir = os.path.join(os.getenv("APPDATA"), "CoreCommander", "logs")
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)

        # Cria um ficheiro de log único para a sessão atual
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.log_file = os.path.join(self.log_dir, f"session_{timestamp}.log")

    def _write(self, level, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {message}"

        # Imprime no terminal (e por consequência, na UI da nossa aplicação)
        print(formatted_msg)

        # Grava no ficheiro de forma persistente
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(formatted_msg + "\n")

    def info(self, message):
        self._write("INFO", message)

    def warning(self, message):
        self._write("AVISO", message)

    def error(self, message):
        self._write("ERRO", message)

    def success(self, message):
        self._write("SUCESSO", message)


# Instância global (Singleton) para ser usada por todo o projeto
sys_logger = Logger()
