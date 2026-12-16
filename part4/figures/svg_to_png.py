#!/usr/bin/env python3
"""Render every fig_p4_*.svg in this folder to PNG at 2x (headless Chromium via Playwright)."""
import asyncio
import re
from pathlib import Path
from playwright.async_api import async_playwright

HERE = Path(__file__).parent


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for svg in sorted(HERE.glob("fig_p4_*.svg")):
            t = svg.read_text()
            w, h = map(float, re.search(r'width="([\d.]+)" height="([\d.]+)"', t).groups())
            pg = await b.new_page(viewport={"width": int(w), "height": int(h)}, device_scale_factor=2)
            await pg.set_content(f"<html><body style='margin:0'>{t}</body></html>")
            await pg.screenshot(path=str(svg.with_suffix(".png")), clip={"x": 0, "y": 0, "width": w, "height": h})
            print(svg.with_suffix(".png").name)
        await b.close()

asyncio.run(main())
