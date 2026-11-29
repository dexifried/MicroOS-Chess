from pathlib import Path
import sys, io, zlib, concurrent.futures, urllib.request
from PIL import Image
from playwright.sync_api import sync_playwright
r=Path(__file__).resolve().parent
assets=r/"assets"; assets.mkdir(exist_ok=True)
names=[c+p for c in "wb" for p in "PNBRQK"]
pack=bytearray()
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":50,"height":50},device_scale_factor=1)
    for n in names:
        svg=(assets/(n+".svg")).read_text(encoding="utf8")
        page.set_content('<style>html,body{margin:0;background:transparent}svg{display:block;width:50px;height:50px}</style>'+svg)
        im=Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
        assert im.size==(50,50) and im.getchannel("A").getextrema()==(0,255)
        im.save(assets/(n+".png"))
        pack.extend(im.tobytes())
    browser.close()
assert len(pack)==120000
(assets/"CBURNETT.RG2").write_bytes(pack)
crc=zlib.crc32(pack)
(r/"src"/"AssetMeta.h").write_text(f"#pragma once\nconstexpr uint32_t ASSET_SIZE={len(pack)}u;\nconstexpr uint32_t ASSET_CRC=0x{crc:08x}u;\n")
(assets/"NOTICE.txt").write_text("Cburnett chess pieces by Colin M. L. Burnett. Source: https://github.com/lichess-org/lila/tree/master/public/piece/cburnett ; Lichess COPYING.md lists GPLv2+. Unmodified SVGs included here; rasterized to 50x50 RGBA.\n")
print("12 premade SVGs, RGBA atlas bytes",len(pack),"crc",hex(crc))
