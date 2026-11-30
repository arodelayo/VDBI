from collections import deque
from pathlib import Path
from PIL import Image, ImageOps

# VDBI - Normalisation des images produits
# 1. Placez les images dans "a-traiter"
# 2. Lancez : py normaliser.py
# 3. Retrouvez les PNG 1000 x 1000 dans "normalisees"

BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "a-traiter"
OUTPUT_DIR = BASE_DIR / "normalisees"

CANVAS_SIZE = (1000, 1000)
TARGET_WIDTH = 820  # Largeur cible de la chaussure visible (~820 px)


def _is_bg_like(pixel: tuple[int, int, int, int], ref_rgb: tuple[int, int, int], tol: int = 24) -> bool:
    r, g, b, a = pixel
    if a < 15:
        return True
    near_white = r >= 235 and g >= 235 and b >= 235
    near_ref = (
        abs(r - ref_rgb[0]) <= tol
        and abs(g - ref_rgb[1]) <= tol
        and abs(b - ref_rgb[2]) <= tol
    )
    return near_white or near_ref


def remove_outer_background(rgba: Image.Image) -> Image.Image:
    """Rend transparent le fond extérieur connecté aux bords tout en gardant la chaussure intacte."""
    img = rgba.copy()
    w, h = img.size
    pixels = img.load()

    has_existing_alpha = any(
        pixels[x, y][3] < 250
        for x in (0, w - 1)
        for y in range(h)
    ) or any(
        pixels[x, y][3] < 250
        for y in (0, h - 1)
        for x in range(w)
    )
    if has_existing_alpha:
        return img

    corners = [
        pixels[0, 0][:3],
        pixels[w - 1, 0][:3],
        pixels[0, h - 1][:3],
        pixels[w - 1, h - 1][:3],
    ]
    ref_rgb = tuple(sum(c[i] for c in corners) // 4 for i in range(3))

    visited = bytearray(w * h)
    queue: deque[tuple[int, int]] = deque()

    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not visited[idx] and _is_bg_like(pixels[x, y], ref_rgb):
                visited[idx] = 1
                queue.append((x, y))

    for y in range(h):
        for x in (0, w - 1):
            idx = y * w + x
            if not visited[idx] and _is_bg_like(pixels[x, y], ref_rgb):
                visited[idx] = 1
                queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        r, g, b, a = pixels[cx, cy]
        pixels[cx, cy] = (r, g, b, 0)

        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                nidx = ny * w + nx
                if not visited[nidx] and _is_bg_like(pixels[nx, ny], ref_rgb):
                    visited[nidx] = 1
                    queue.append((nx, ny))

    return img


def crop_to_subject(rgba: Image.Image) -> Image.Image:
    alpha = rgba.split()[-1]
    bbox = alpha.getbbox()
    if bbox:
        return rgba.crop(bbox)
    return rgba


def normaliser_image(source: Path, destination: Path) -> None:
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGBA")

    detoured = remove_outer_background(image)
    subject = crop_to_subject(detoured)

    # Mise à l'échelle exacte sur TARGET_WIDTH en conservant les proportions
    ratio = TARGET_WIDTH / max(1, subject.width)
    new_w = TARGET_WIDTH
    new_h = max(1, round(subject.height * ratio))

    # Sécurité si une image très haute dépasse la hauteur du canevas
    if new_h > CANVAS_SIZE[1] - 40:
        scale_h = (CANVAS_SIZE[1] - 40) / new_h
        new_w = max(1, round(new_w * scale_h))
        new_h = max(1, round(new_h * scale_h))

    resized = subject.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    x = (CANVAS_SIZE[0] - resized.width) // 2
    y = (CANVAS_SIZE[1] - resized.height) // 2
    canvas.alpha_composite(resized, (x, y))

    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, "PNG", optimize=True)


def main() -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    extensions = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
    images = [
        p for p in INPUT_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in extensions
    ]

    if not images:
        print("Aucune image trouvee dans 'a-traiter'.")
        print("Ajoutez vos images puis relancez : py normaliser.py")
        return

    done = 0
    for source in images:
        destination = OUTPUT_DIR / f"{source.stem}.png"
        try:
            normaliser_image(source, destination)
            print(f"OK : {source.name} -> normalisees/{destination.name}")
            done += 1
        except Exception as exc:
            print(f"ERREUR avec {source.name} : {exc}")

    print(f"\nTermine : {done}/{len(images)} image(s) normalisee(s).")
    print("Les images originales de 'a-traiter' sont conservees.")


if __name__ == "__main__":
    main()