from ursina import *
import time

app = Ursina(vsync=False, borderless=False)

window.title = "CoreCommander Benchmark - Simulador 3D"
window.color = color.rgb(15, 15, 15)

camera.background_color = color.rgb(15, 15, 15)

hud_bg = Entity(
    parent=camera.ui,
    model='quad',
    color=color.rgba(10, 10, 10, 0.85),
    scale=(0.72, 0.40),
    position=(-0.51, 0.35),
    z=2
)

instructions_bg = Entity(
    parent=camera.ui,
    model='quad',
    color=color.rgba(15, 30, 45, 0.9),
    scale=(0.72, 0.28),
    position=(-0.51, -0.01),
    z=2
)

fps_bg = Entity(
    parent=camera.ui,
    model='quad',
    color=color.rgba(10, 10, 10, 0.85),
    scale=(0.24, 0.12),
    position=(0.72, 0.43),
    z=2
)

window.fps_counter.enabled = True
window.fps_counter.scale = 2
window.fps_counter.color = color.green
window.fps_counter.position = (0.62, 0.46)
window.fps_counter.z = 1

esfera_principal = Entity(
    model='sphere', 
    color=color.cyan, 
    scale=4,
    rotation=(45, 45, 0)
)

loop_iterations = 1000
calibrado = False
tempo_inicial = time.time()

texto_titulo = Text(
    text="BENCHMARK ENGINE ATIVO\nTaxa de Quadros Desbloqueada",
    position=(-0.84, 0.49),
    color=color.white,
    scale=1.4,
    z=1
)

texto_carga = Text(
    text="",
    position=(-0.84, 0.35),
    color=color.orange,
    scale=1.1,
    z=1
)

warning_text = Text(
    text="A inicializar motores...",
    position=(-0.84, 0.21),
    color=color.gray,
    scale=1.2,
    z=1
)

def atualizar_interface_texto():
    status = "⚙️ A calibrar para o seu CPU..." if not calibrado else "✔️ Calibração Concluída"
    texto_carga.text = (
        f"Estado: {status}\n"
        f"Carga: {loop_iterations} iterações/frame\n"
        f"[Setas Cima/Baixo] Ajuste manual (+/- 10000)"
    )

atualizar_interface_texto()

def input(key):
    global loop_iterations, calibrado
    if key == 'up arrow':
        calibrado = True
        loop_iterations += 10000
        loop_iterations = min(loop_iterations, 500000)
        atualizar_interface_texto()
    elif key == 'down arrow':
        calibrado = True
        loop_iterations -= 10000
        loop_iterations = max(loop_iterations, 0)
        atualizar_interface_texto()

def update():
    global loop_iterations, calibrado
    
    esfera_principal.rotation_y += 50 * time.dt
    esfera_principal.rotation_x += 25 * time.dt
    
    if not calibrado:
        tempo_decorrido = time.time() - tempo_inicial
        if tempo_decorrido < 3.0:
            fps_atual = 1.0 / max(0.0001, time.dt)
            if fps_atual > 130:
                loop_iterations += 5000
            elif fps_atual < 110 and loop_iterations > 5000:
                loop_iterations -= 2000
            atualizar_interface_texto()
        else:
            calibrado = True
            atualizar_interface_texto()
    
    carga_falsa = 0
    for i in range(loop_iterations):
        carga_falsa += (i * 0.0001) ** 2
        
    if time.dt > 0.016: 
        esfera_principal.color = color.red
        warning_text.text = "⚠️ QUEDA DE PERFORMANCE DETETADA!"
        warning_text.color = color.red
        window.fps_counter.color = color.red
    else:
        esfera_principal.color = color.cyan
        warning_text.text = "✔️ Performance Estável (Núcleo Protegido)"
        warning_text.color = color.gray
        window.fps_counter.color = color.green

app.run()