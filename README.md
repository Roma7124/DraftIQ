# DraftIQ

Herramienta local para preparar picks y bans de League of Legends. Está pensada
para jugadores, entrenadores y equipos competitivos que quieren practicar
drafts y consultar estadísticas sin cambiar de herramienta durante la selección.

## Qué incluye

- Simulador manual con ambos lados, posición editable, deshacer y recuperación.
- Series BO1, BO3 y BO5, con formato estándar o Full Fearless.
- Meta, counters y sinergias con muestras, ventanas explícitas y procedencia.
- Scouting local de jugadores y equipos, pools S/A/B/C y laboratorio de dos campeones.
- Historial de decisiones y explicación guardada cuando había una recomendación.
- Recomendaciones **experimentales**: política vigente por defecto; A y B en
  Avanzado. El rival automático no se activa al iniciar ni al recuperar una partida.

![Simulador de DraftIQ con equipos y catálogo ficticios](docs/captura-simulador.png)

## Instalar y abrir en Windows

1. Instala [Python 3.11](https://www.python.org/downloads/) con el lanzador
   `py` y [Node.js](https://nodejs.org/) (26.13.1 verificado en el entorno
   del proyecto; Vite requiere 22.12 o posterior para esta instalación).
2. Ejecuta [INSTALAR_DRAFTIQ.bat](INSTALAR_DRAFTIQ.bat). Usa los locks para
   crear y reutilizar el entorno, compila la interfaz y obtiene Data Dragon
   si no hay catálogo local. No descarga datos competitivos.
3. Ejecuta [INICIAR_DRAFTIQ.bat](INICIAR_DRAFTIQ.bat) y abre
   **http://127.0.0.1:8000**. Deja abierta la consola; Ctrl+C detiene el servidor.

Si falta el catálogo, repite la instalación con acceso al CDN oficial. Si ya
tienes una sesión, conserva la versión del catálogo que usa. No hace falta
copiar bases del desarrollador ni configurar una clave. Sin datos competitivos
el simulador manual funciona localmente y las vistas estadísticas no muestran
resultados inventados. Scouting en vivo es opcional y requiere una clave propia
y el alcance correspondiente; nunca publiques tu `.env`.

## Uso

Elige **Mi lado** y, si corresponde, crea una serie. Usa **Equipo y pools** para
editar y confirmar tus categorías. **/** enfoca la búsqueda, **Enter** selecciona
o confirma según la configuración, y **Ctrl+Z** deshace. **i** abre la ficha;
**≡** consulta evidencia sin elegir al campeón. En **Meta**, abre el laboratorio
para comparar dos campeones sin iniciar un draft. En **Series**, revisa los
bloqueos y el historial guardado.

## Datos, privacidad y respaldo

El catálogo se obtiene de [Data Dragon](https://developer.riotgames.com/docs/lol#data-dragon).
Para analizar competiciones, obtén un CSV de [Oracle’s Elixir](https://oracleselixir.com/tools/downloads)
según las condiciones del editor y usa **Meta → Importar CSV**. El análisis se
hace localmente. No se distribuyen CSV, bases, iconos de Riot, claves ni sesiones.
Para respaldar tu instalación, detén el servidor y copia `data/` a una
ubicación privada. Conserva cualquier credencial por separado.

## Arquitectura y pruebas

React y TypeScript, compilados con Vite, consumen una API FastAPI. El dominio
Python valida turnos y legalidad; SQLite separa las bases de draft, scouting
y competiciones. La interfaz y el servidor se ejecutan en el mismo equipo.

Desde la raíz, después de instalar:

    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe -m ruff check .
    npm.cmd run build
    npx.cmd playwright install chromium --only-shell
    npm.cmd test

La regresión histórica de navegador requiere un catálogo local y una base OE
autorizada compatible con sus comprobaciones. La instalación y el arranque con
bases vacías se validan por separado, sin copiar datos privados ni usar Riot API.

## Límites y estado

DraftIQ describe datos observados y sus límites. No predice el ganador,
no certifica un draft óptimo ni afirma superar herramientas comerciales.
La utilidad estratégica de las recomendaciones sigue sin validación humana.
Los experimentos de ventanas no justificaron cambiar el ranking; las pruebas
de modelos económicos quedaron inconcluyentes respecto a su objetivo y no se
integraron en el producto. El desarrollo activo queda congelado en este cierre.

Consulta [las atribuciones](ATRIBUCIONES.md) y [las notas de lanzamiento](NOTAS_LANZAMIENTO.md).
