"""Pixel and geometry checks on the same textures used at the table."""

import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

from .workspace import QA, ROOT, temporary_directory

CHECK = """ink=>{
 const {card,codes,pips,ranks}=Deck
 const errors=[],tiles=new Set(),faces=new Set(),inks=new Set()
 for(const id of codes){
    const [rank,suit]=id,canvas=card(id,ink),data=canvas.getContext('2d').getImageData(0,0,72,100).data
    const pixel=(x,y)=>Array.from(data.slice((y*72+x)*4,(y*72+x)*4+3)).join(',')
    const fg=ink==='four'?{s:'22,58,132',c:'0,101,77',d:'213,87,8',h:'213,29,70'}[suit]:('hd'.includes(suit)?'213,29,70':'22,25,51')
    let marks=0
    for(let y=4;y<=31;y++)for(let x=3;x<15;x++){
       if(pixel(x,y)===fg)marks++
       if((pixel(x,y)===fg)!==(pixel(71-x,97-y)===fg))errors.push(id+' index')
    }
    if(marks<90)errors.push(id+' index missing')
    const spots=pips(rank)
    if(spots.length!==(rank==='A'?1:rank==='T'?10:Number(rank)||0))errors.push(id+' pip count')
    for(const [x,y] of spots)if(pixel(x,y)!==fg)errors.push(id+' pip')
    if('JQK'.includes(rank)){
      const bits=[]
      for(let y=7;y<44;y++)for(let x=17;x<55;x++){
         if(pixel(x,y)!==pixel(71-x,97-y))errors.push(id+' rotation')
         bits.push(pixel(x,y))
      }
      faces.add(bits.join())
    }
    inks.add(fg);tiles.add(canvas.toDataURL());document.body.append(canvas)
 }
 return {errors:[...new Set(errors)],count:tiles.size,courts:faces.size,colors:inks.size}
}"""


def run():
    with temporary_directory() as temp, sync_playwright() as p:
        js = Path(temp) / "deck.js"
        esbuild = (
            ROOT
            / "frontend/node_modules/.bin"
            / ("esbuild.cmd" if os.name == "nt" else "esbuild")
        )
        subprocess.run(
            [
                esbuild,
                "frontend/src/table/deck.ts",
                "--bundle",
                "--global-name=Deck",
                "--outfile=" + str(js),
            ],
            cwd=ROOT,
            check=True,
        )
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1320, "height": 600})
        page.add_script_tag(path=js)
        page.add_style_tag(
            content="body{background:#10282d;display:grid;grid-template-columns:repeat(13,1fr);gap:5px;margin:14px}canvas{width:100%;image-rendering:pixelated}"
        )
        for ink in ["classic", "four"]:
            page.evaluate("document.body.replaceChildren()")
            result = page.evaluate(CHECK, ink)
            print(ink, result)
            page.screenshot(path=QA / ("deck-" + ink + ".png"), full_page=True)
            assert result == dict(
                errors=[], count=52, courts=12, colors=2 if ink == "classic" else 4
            )
        browser.close()


if __name__ == "__main__":
    run()
