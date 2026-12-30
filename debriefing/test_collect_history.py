import os
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw


SCRIPT_DIR = Path(__file__).resolve().parent


class RewindImageTests(unittest.TestCase):
    def test_favourite_maps_panel_uses_altis_image_and_keeps_text(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            debriefing = root / "debriefing"
            for name in ("history", "output", "resources/fonts", "resources/templates", "resources/medals"):
                (debriefing / name).mkdir(parents=True)

            for name in (
                "fonts/Purista-Medium.ttf",
                "fonts/Purista-Bold.ttf",
                "templates/debriefing_template_long.png",
                "medals/medal_generic.png",
            ):
                shutil.copy2(SCRIPT_DIR / "resources" / name, debriefing / "resources" / name)
            Image.new("RGB", (400, 200), (240, 20, 20)).save(
                debriefing / "resources" / "altis.jpg"
            )
            players = "\n".join(
                f'class p{index} {{name="{name}"; killsInfantry=10; killsSoft=2; killsArmor=3; killsAir=4; killsTotal=10; killed=1;}};'
                for index, name in enumerate(
                    ("TheDaveinator", "Alpha", "Bravo", "Charlie", "Delta", "Echo")
                )
            )
            (debriefing / "history" / "operation.log").write_text(
                f'mission="operation"; island="altis"; duration=3600;\n{players}',
                encoding="utf-8",
            )

            rendered_text = []
            original_text = ImageDraw.ImageDraw.text

            def capture_text(draw, xy, text, *args, **kwargs):
                rendered_text.append((xy, text))
                return original_text(draw, xy, text, *args, **kwargs)

            original_cwd = os.getcwd()
            try:
                os.chdir(root)
                with patch.object(Image.Image, "show"), patch.object(
                    ImageDraw.ImageDraw, "text", capture_text
                ):
                    runpy.run_path(str(SCRIPT_DIR / "collect_history.py"), run_name="__main__")
            finally:
                os.chdir(original_cwd)

            with Image.open(debriefing / "output" / "am2_rewind_2026.png") as image:
                red, green, blue, _ = image.getpixel((800, 420))
                self.assertGreater(red, green * 2)
                self.assertGreater(red, blue * 2)
            self.assertIn(((864, 133), "FAVOURITE MAPS"), rendered_text)
            self.assertIn(((806, 160), "Altis"), rendered_text)
            self.assertIn(((939, 160), "1"), rendered_text)
            self.assertIn(((219, 132), "Name"), rendered_text)
            self.assertIn(((338, 132), "Infantry"), rendered_text)
            self.assertIn(((713, 132), "Operations"), rendered_text)
            self.assertIn(((217, 155), "TheDaveinator"), rendered_text)
            self.assertIn(((338, 155), "10"), rendered_text)
            self.assertIn(((217, 175), "Alpha"), rendered_text)
            for position in ((372, 132), (563, 132), (753, 132)):
                self.assertFalse(any(xy == position for xy, _ in rendered_text))
            self.assertIn(((864, 545), "REWIND STATS"), rendered_text)
            for index, (label, value) in enumerate((
                ("Unique players", "6"),
                ("Operations", "1"),
                ("Unique maps", "1"),
                ("Total kills", "114"),
                ("Total deaths", "6"),
                ("Light vehicle kills", "12"),
                ("Armored kills", "18"),
                ("Air kills", "24"),
            )):
                y_position = 576 + index * 29
                self.assertIn(((787, y_position), label), rendered_text)
                self.assertIn(((941, y_position), value), rendered_text)


if __name__ == "__main__":
    unittest.main()
