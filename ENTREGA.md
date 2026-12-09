# Cómo entregar la versión final del proyecto

Cada grupo entrega en **un repositorio propio**, creado a partir de esta plantilla dentro
de la organización del curso. Ahí van las diapositivas del pitch, el video de la demo, el
código y el README lleno.

**Plazo:** el 9 de diciembre, antes de la sustentación. Se califica lo que esté en la rama
`main` a esa hora. GitHub registra la hora de cada push en la vista **Activity** del
repositorio (el enlace está en la columna derecha de la página principal).

## 1. Crear el repositorio (lo hace un solo integrante)

1. Abran
   [github.com/IntroSistemasInteligentes-2026-2/entrega-proyecto-ejemplo](https://github.com/IntroSistemasInteligentes-2026-2/entrega-proyecto-ejemplo)
   y pulsen **Use this template → Create a new repository**.
2. En **Owner** escojan **IntroSistemasInteligentes-2026-2**. Si lo crean en su cuenta
   personal, el docente no lo puede ver.
3. En **Repository name** pongan el nombre del grupo, en minúsculas y con guiones: el
   mismo de la rama de la propuesta, por ejemplo `chat-bite`.
4. Marquen **Private** y pulsen **Create repository**.

## 2. Agregar a los demás integrantes

Quien creó el repositorio entra a **Settings → Collaborators and teams → Add people**,
busca a cada compañero por su usuario de GitHub y le da el rol **Write**. Como todos son
miembros de la organización, el acceso queda de una vez, sin invitación que aceptar.

## 3. Clonar, llenar y subir

```
git clone https://github.com/IntroSistemasInteligentes-2026-2/nombre-del-grupo.git
cd nombre-del-grupo
```

Pongan cada cosa en su carpeta. Cada una tiene un `README.md` que dice qué va y cuánto
puede pesar.

| Carpeta | Qué va |
|---|---|
| `diapositivas/` | `pitch.pdf`, las diapositivas del pitch exportadas a PDF |
| `video/` | `demo.mp4`, la demo grabada, el respaldo de la demo en vivo |
| `codigo/` | El código de la aplicación y su `requirements.txt` o `package.json` |
| `datos/` | Una muestra de los datos, o el enlace a ellos |
| `modelos/` | Los modelos entrenados, o el enlace a ellos |
| `evaluacion/` | El script o notebook que compara con la línea base |

Llenen el `README.md` principal (borren el recuadro de instrucciones del comienzo) y
suban los cambios:

```
git add -A
git commit -m "Entrega final"
git push
```

Abran el repositorio en el navegador y revisen que estén todos los archivos.

## Si ya tienen el código en otro repositorio

- **La forma más simple:** copien los archivos del proyecto a la carpeta `codigo/` del
  repositorio nuevo y súbanlos. El historial de commits del repositorio viejo no pasa.
- **Para conservar el historial:** si el repositorio viejo es de uno de ustedes, pueden
  transferirlo a la organización desde **Settings → General → Danger Zone → Transfer
  ownership**, con **IntroSistemasInteligentes-2026-2** como dueño nuevo. En ese caso no
  usan la plantilla: creen ustedes las carpetas `diapositivas/` y `video/`, y llenen un
  README con las mismas secciones de esta plantilla.

## Archivos grandes

GitHub rechaza cualquier archivo de más de 100 MB, y conviene que ninguno pase de 50 MB.

- **Datos y modelos pesados:** súbanlos a Google Drive o a Hugging Face y pongan el enlace
  en `datos/README.md` o en `modelos/README.md`.
- **El video:** expórtenlo a 720p. Si sigue pesando más de 50 MB, se puede comprimir con
  HandBrake (el ajuste «Fast 720p30») o con ffmpeg:

  ```
  ffmpeg -i grabacion.mov -vf scale=-2:720 -c:v libx264 -crf 28 -c:a aac -b:a 96k demo.mp4
  ```

  Si aun así pesa más, súbanlo a YouTube sin listar o a Drive y pongan el enlace en
  `video/README.md`.
- **Carpetas que se reconstruyen** (`node_modules`, `.venv`, `__pycache__`): el
  `.gitignore` de la plantilla ya las deja por fuera.

## Claves y contraseñas

Las claves de API van en un archivo `.env`, que el `.gitignore` deja por fuera. Si
necesitan mostrar qué variables usa la aplicación, hagan un `.env.ejemplo` con los
nombres y sin los valores.

Si una clave llega a subirse, cámbienla en el servicio que la dio. Borrarla del
repositorio no basta, porque queda en el historial.

## Si GitHub rechaza el push

**«refusing to allow an OAuth App to create or update workflow … without `workflow`
scope».** El proyecto trae una carpeta `.github/workflows/`. Si no la usan, bórrenla y
vuelvan a hacer commit. Si la necesitan, denle ese permiso a su sesión con
`gh auth refresh -s workflow`, o suban por SSH.

**«GH001: Large files detected».** Hay un archivo de más de 100 MB en algún commit.
Borrarlo en un commit nuevo no basta, porque sigue en el historial. Deshagan los commits
que no se han subido, sin perder los cambios, y vuelvan a hacerlos sin ese archivo:

```
git reset --soft origin/main
git rm --cached ruta/del/archivo
echo "ruta/del/archivo" >> .gitignore
git add -A
git commit -m "Entrega final"
git push
```

**«rejected … (fetch first)»** o **«non-fast-forward»**. Un compañero subió algo que
ustedes no tienen. Traigan sus cambios y vuelvan a subir:

```
git pull --rebase
git push
```

**«Repository not found»** o **«Permission denied»**. Quien creó el repositorio no los
ha agregado como colaboradores, o git está usando otra cuenta de GitHub. Revisen en
**Settings → Collaborators and teams** que aparezcan con el rol **Write**.

## Lo que mira el jurado

La rúbrica está en el
[enunciado del proyecto final](https://introsistemasinteligentes.com/documento/evaluacion/proyecto).
El README sigue sus criterios: para quién es el producto, cómo se corre, qué del curso
usa, cómo midieron que funciona contra una línea base y dónde falla. La sección «Uso de
herramientas de IA» es obligatoria.
