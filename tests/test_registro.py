from app.trabajos import Registro


def test_estado_inmutable_y_expiracion():
    t = [0.0]
    reg = Registro(ttl_s=10, reloj=lambda: t[0])
    a = reg.crear("a.mp3")
    reg.actualizar(a.id, estado="completado", progreso=0.4)
    assert reg.obtener(a.id).progreso == 0.4 and a.progreso == 0.0
    t[0] = 11
    reg.limpiar()
    assert reg.obtener(a.id) is None


def test_progreso_se_limita_a_0_1():
    reg = Registro()
    a = reg.crear("a.mp3")
    reg.actualizar(a.id, progreso=5)
    assert reg.obtener(a.id).progreso == 1.0
