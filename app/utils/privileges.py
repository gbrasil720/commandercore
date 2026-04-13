import ctypes
import os
import sys


def is_admin():
    """
    Verifica se o processo atual possui privilégios de Administrador no Windows.
    Retorna True se for Admin, False caso contrário.
    """
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def elevate_privileges():
    """
    Se o programa não for Administrador, invoca a janela do UAC do Windows
    pedindo permissão. Se o utilizador aceitar, reinicia o programa como Admin
    e fecha a instância atual.
    """
    if not is_admin():
        print("[Segurança] Solicitando elevação de privilégios via UAC...")
        # Recria o comando exato que o utilizador usou para abrir o programa
        script = os.path.abspath(sys.argv[0])
        params = " ".join([script] + sys.argv[1:])

        # Chama a API do Windows para reiniciar com 'runas' (Modo Admin)
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )

        # Se ret <= 32, houve um erro (ex: utilizador clicou em "Não" no UAC)
        if ret <= 32:
            print(
                "[Segurança] Permissão negada pelo utilizador. O programa será encerrado."
            )

        sys.exit()
