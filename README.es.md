# kicad-rulebook

**Reglas de diseño para KiCad que se comprueban solas.** Un reglamento de reglas prácticas de esquema y PCB, cada
una con el fallo real que la originó, y las herramientas para aplicarlas: comprobaciones automáticas, BOM y precios,
Gerbers para cualquier fabricante y guías de montaje imprimibles con casillas que se pueden marcar.

Funciona como herramienta de línea de comandos (`krb`), como servidor MCP y como plugin de Claude Code. Es general
para KiCad: las reglas se agrupan por **dominio** (general, alimentación, audio analógico, alta tensión y válvulas,
MCU y digital, señal mixta, fabricación y montaje), y cada placa activa solo los que le tocan.

[English](README.md)

## Qué incluye

- **143 reglas** en [`rules/`](rules/), una ficha por regla: la regla, el porqué (con el incidente que la originó),
  alternativas, fuentes y si se comprueba automáticamente.
- **Niveles:**
  - `required`: corrección eléctrica o fallo real conocido.
  - `recommended`: buena práctica; sale como aviso.
  - `preference`: estilo; desactivada salvo que un perfil la active.
- **Perfiles** en [`profiles/`](profiles/): conjuntos de preferencias. Si una preferencia tiene una alternativa
  razonable (XLR en panel o en la PCB), se documentan las dos y el perfil elige.
- **Esquemas legibles:** las hojas se miden tal como las dibuja KiCad. Ningún texto pisa otro texto, un cable o un
  símbolo; el dibujo queda centrado y separado del marco y del cajetín; las notas no se pegan al circuito, y ningún
  cable atraviesa un símbolo.
- **Comprobaciones:** unas 40 sobre la netlist y el `.kicad_pcb`, más ERC y DRC (con paridad de esquema) de kicad-cli
  en el mismo informe.
- **BOM y compras:** BOM agrupada; CSV para Mouser (cantidad en la primera columna) y DigiKey; precio, stock, estado
  y pedido mínimo con las APIs de los distribuidores.
- **Fabricación:** zip de Gerbers y taladros para cualquier fabricante (JLCPCB, PCBWay, OSH Park, Aisler,
  Eurocircuits…), con todas las capas de cobre de la placa y, si se pide, el fichero de posiciones. Para el montaje
  en JLC, la BOM y el CPL en su formato con corrección de rotaciones.
- **Guía de montaje:** PDF con la lista en orden de montaje, código de colores de las resistencias y **casillas de
  formulario reales** (se marcan en Vista Previa, Acrobat o el navegador, y se guardan), más el mapa de la placa.
- **Revisión de diseño:** paquete (netlist + informe + reglas) para una revisión con un LLM; dentro de Claude Code
  la hace la skill `design-review`.

## Instalación

Necesita KiCad 8 o posterior (probado con 10.0) por `kicad-cli`.

```sh
pipx install "kicad-rulebook[pdf]"            # o: uv tool install "kicad-rulebook[pdf]"
brew install damschwartz/tap/kicad-rulebook   # con Homebrew
krb doctor                                    # comprueba kicad-cli, PyMuPDF y credenciales
```

Plugin de Claude Code:

```
/plugin marketplace add damschwartz/kicad-rulebook
/plugin install kicad-rulebook@kicad-rulebook
```

Solo el servidor MCP: `claude mcp add kicad-rulebook -- krb mcp`.

Solo las skills (cualquier agente que lea skills `SKILL.md`: Claude Code, Cursor, Copilot, Codex y otros). Las siete
de [`skills/`](skills/) son carpetas que llaman al comando `krb`, así que necesitan la herramienta instalada (salvo `audio-circuit-lab`, que necesita ngspice):

| Skill | Qué hace |
|---|---|
| `kicad-design` | Reglas y forma de trabajar al dibujar o editar un esquema o una placa. |
| `check-project` | Pasa las comprobaciones, el ERC y el DRC, y explica cada fallo con su arreglo. |
| `schematic-readability` | Sin textos pisados, dibujo centrado, notas separadas y ERC limpio, con las comprobaciones que lo demuestran. |
| `design-review` | Revisión del diseño por orden de riesgo, más allá de las comprobaciones automáticas. |
| `bom-and-sourcing` | BOM, precios, stock, cantidad mínima, sustitutos, ficheros para proveedores, Gerbers y ficheros de montaje para JLC. |
| `assembly-guide` | La guía de montaje imprimible con casillas y mapa de la placa. |
| `audio-circuit-lab` | De un encargo a un circuito simulado: previo de phono MM (RIAA) o previo de micro con transformador, con un integrado o el Red Robin (operacional discreto 2520), medido en ngspice. Necesita ngspice, no `krb`. |

Copia las carpetas que quieras en la carpeta de skills de tu agente (en Claude Code, `~/.claude/skills/` o
`.claude/skills/` del proyecto), o instálalas con `npx skills add damschwartz/kicad-rulebook`.

## Uso

```sh
krb check [proyecto]              # reglas + ERC + DRC; -f md|json, --only PWR,SCH-009
krb rules show SCH-011            # una regla con su porqué
krb init                          # crea krb.toml con los dominios detectados
krb bom -f mouser -n 5 -o mouser.csv
krb price -n 5                    # stock, precio, estado, pedido mínimo
krb fab --pos                     # Gerbers + taladros para cualquier fabricante, y posiciones
krb jlc                           # el mismo zip + BOM/CPL para el montaje en JLC
krb assembly --lang es -n 2       # guía de montaje en PDF
```

La configuración del proyecto va en un `krb.toml` opcional. Hay un ejemplo en el [README en inglés](README.md#configuration-krbtoml-optional).

Las credenciales de las APIs de compra se leen solo de variables de entorno: [docs/purchasing-apis.md](docs/purchasing-apis.md).

## Ejemplo

[`examples/riaa-preamp`](examples/riaa-preamp/) es un previo de phono RIAA con transistores discretos. Un archivo
de Python describe el circuito. Con él se generan el esquema de KiCad y la simulación de ngspice, y la netlist del
esquema se comprueba contra ese archivo. Después, `krb check`, `krb bom` y `krb price` se ejecutan sobre el
proyecto. Es la forma más rápida de ver el flujo completo.

## Contribuir

El repo es también una bitácora: cada regla que enseña un proyecto entra con su porqué. Ver [CONTRIBUTING.md](CONTRIBUTING.md).

## Licencia

MIT. Las reglas citan sus fuentes (notas de aplicación, normas, libros), sin reproducir texto con copyright.
