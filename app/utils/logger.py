import atexit
import datetime
import os


class Logger:
    """
    Sistema centralizado de Logs.
    Imprime mensagens no terminal e guarda-as num ficheiro de texto para auditoria.

    Usa um handle de ficheiro persistente (buffering=1, line-buffered) para
    evitar um open/close por cada linha de log.
    """

    def __init__(self):
        self.log_dir = os.path.join(os.getenv("APPDATA"), "CoreCommander", "logs")
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.log_file = os.path.join(self.log_dir, f"session_{timestamp}.log")

        self._handle = open(self.log_file, "a", encoding="utf-8", buffering=1)
        atexit.register(self._close)

    def _close(self):
        if self._handle and not self._handle.closed:
            self._handle.close()

    def _write(self, level, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {message}"

        print(formatted_msg)

        self._handle.write(formatted_msg + "\n")

    def info(self, message):
        self._write("INFO", message)

    def warning(self, message):
        self._write("AVISO", message)

    def error(self, message):
        self._write("ERRO", message)

    def success(self, message):
        self._write("SUCESSO", message)


sys_logger = Logger()
