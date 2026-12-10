# Manual de usuario y sustentación

NeuroVision es un prototipo educativo, no diagnóstico.

## Inicio

Instalar las dependencias siguiendo el README raíz.

Backend, desde la raíz con el entorno virtual activo:

```bash
python -m uvicorn main:crear_app_perfil_demostracion --factory --host 127.0.0.1 --port 8000
```

Interfaz, en otra terminal:

```bash
cd capa_1_interfaz
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Abrir http://127.0.0.1:5173/ y comprobar API ok.

## Operación

1. Elegir modalidad y cargar el original autorizado.
2. Definir ROI y pulsar Aplicar ROI numérica si se editan los campos.
3. Introducir semillas de ambas clases, dentro de la ROI.
4. Configurar beta, umbral, omega, tolerancias y máximo de barridos.
5. Ejecutar SOR y comprobar estado y residuo.
6. Navegar cortes y rotar la superficie cuando corresponda.
7. Seleccionar la ejecución que se desea evaluar o exportar.
8. Evaluar únicamente con referencia compatible y autorizada.
9. Exportar CSV y PNG de la ejecución seleccionada.

La referencia no interviene en SOR. Dice e IoU solo evalúan la ROI.
Si SOR no converge, revisar el diagnóstico; no se publica máscara válida.
Una malla PARTIAL no representa una superficie tumoral completa.

## Configuraciones preparadas

Las carpetas locales de demostración contienen originales y referencias.
Los datos médicos y sus exportaciones no se incluyen en Git.

### DEMO-2D-01

ROI: 96 x 96.

Límites máximos exclusivos:

- x_min: 234
- x_max: 330
- y_min: 138
- y_max: 234

| Coordenadas | Clase |
|---|---|
| (280, 160) | Primer plano |
| (300, 160) | Primer plano |
| (306, 178) | Primer plano |
| (294, 180) | Primer plano |
| (254, 168) | Fondo |
| (257, 192) | Fondo |
| (277, 210) | Fondo |
| (308, 212) | Fondo |
| (254, 210) | Fondo |

Beta=20, umbral=0.5, omega=1.9, máximo=2000,
rtol=1e-6, atol=1e-10.

Barridos observados: 751.
Dice: 0.840830; IoU: 0.725373.

### DEMO-2D-02

ROI: 128 x 128.

Límites máximos exclusivos:

- x_min: 218
- x_max: 346
- y_min: 122
- y_max: 250

| Coordenadas | Clase |
|---|---|
| (280, 160) | Primer plano |
| (300, 160) | Primer plano |
| (306, 178) | Primer plano |
| (294, 180) | Primer plano |
| (254, 168) | Fondo |
| (257, 192) | Fondo |
| (277, 210) | Fondo |
| (308, 212) | Fondo |
| (254, 210) | Fondo |

Beta=20, umbral=0.5, omega=1.9, máximo=2000,
rtol=1e-6, atol=1e-10.

Barridos observados: 1720.
Dice: 0.746319; IoU: 0.595302.

### DEMO-3D-01

ROI: 20 x 20 x 20.

Límites máximos exclusivos:

- i_min: 6
- i_max: 26
- j_min: 6
- j_max: 26
- k_min: 6
- k_max: 26

| Coordenadas | Clase |
|---|---|
| (10, 13, 10) | Primer plano |
| (22, 10, 10) | Primer plano |
| (10, 19, 10) | Fondo |
| (13, 22, 10) | Fondo |
| (13, 10, 16) | Primer plano |
| (16, 13, 16) | Primer plano |
| (19, 10, 16) | Fondo |
| (22, 19, 16) | Fondo |
| (10, 19, 22) | Primer plano |
| (16, 10, 22) | Primer plano |
| (22, 16, 22) | Fondo |
| (22, 22, 22) | Fondo |

Beta=20, umbral=0.5, omega=1.9, máximo=2000,
rtol=1e-6, atol=1e-10.

Barridos observados: 237.
Dice: 0.843543; IoU: 0.729421.
Corte axial recomendado: k=16; malla parcial.

### DEMO-3D-02

ROI: 24 x 24 x 24.

Límites máximos exclusivos:

- i_min: 4
- i_max: 28
- j_min: 4
- j_max: 28
- k_min: 4
- k_max: 28

| Coordenadas | Clase |
|---|---|
| (10, 13, 10) | Primer plano |
| (22, 10, 10) | Primer plano |
| (10, 19, 10) | Fondo |
| (13, 22, 10) | Fondo |
| (13, 10, 16) | Primer plano |
| (16, 13, 16) | Primer plano |
| (19, 10, 16) | Fondo |
| (22, 19, 16) | Fondo |
| (10, 19, 22) | Primer plano |
| (16, 10, 22) | Primer plano |
| (22, 16, 22) | Fondo |
| (22, 22, 22) | Fondo |

Beta=20, umbral=0.5, omega=1.9, máximo=2000,
rtol=1e-6, atol=1e-10.

Barridos observados: 456.
Dice: 0.836093; IoU: 0.718350.
Corte axial recomendado: k=16; malla parcial.
