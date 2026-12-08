"""ShotSift — edge AI photo culling pipeline with a LAN web app.

Stage II ports Tier 1 vision to the ASUS UGen300 (Hailo-10H).
Custom scoring logic stays on CPU in both stages — no Hailo model compilation needed.
"""

__version__ = "0.2.0"
