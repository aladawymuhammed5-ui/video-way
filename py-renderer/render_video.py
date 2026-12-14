import time, pathlib, subprocess, shutil
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).parent
FR  = OUT/"frames"; shutil.rmtree(FR, ignore_errors=True); FR.mkdir()
URL = (OUT/"frame.html").as_uri()
W,H,FPS,SECS = 1080,1920,30,10
TOTAL = FPS*SECS

def chunk(args):
    start,n = args
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width":W,"height":H}, device_scale_factor=1)
        pg.goto(URL); pg.wait_for_load_state("load")
        for i in range(start,start+n):
            pg.evaluate(f"window.seek({(i/FPS)%3})")
            pg.screenshot(path=str(FR/f"{i:05d}.jpg"), type="jpeg", quality=92)
        br.close()
    return n

if __name__ == "__main__":
    W3 = 3; per = TOTAL//W3
    jobs = [(i*per, per if i<W3-1 else TOTAL-per*(W3-1)) for i in range(W3)]
    t0=time.perf_counter()
    with ProcessPoolExecutor(max_workers=W3) as ex: list(ex.map(chunk, jobs))
    t_render=time.perf_counter()-t0

    mp4 = OUT/"reel_test.mp4"
    t0=time.perf_counter()
    subprocess.run(["ffmpeg","-y","-framerate",str(FPS),"-i",str(FR/"%05d.jpg"),
        "-c:v","libx264","-preset","medium","-crf","20","-pix_fmt","yuv420p",
        str(mp4)], capture_output=True)
    t_enc=time.perf_counter()-t0

    size=mp4.stat().st_size/1024/1024
    print(f"فيديو {SECS} ثانية — {TOTAL} فريم — {W}x{H} @ {FPS}fps")
    print(f"  الرندر  : {t_render:.1f} ثانية  ({t_render/TOTAL*1000:.0f} ms/frame)")
    print(f"  الإنكود : {t_enc:.1f} ثانية")
    print(f"  الإجمالي: {t_render+t_enc:.1f} ثانية")
    print(f"  الحجم   : {size:.1f} ميجا")
    print(f"  نسبة الوقت: {(t_render+t_enc)/SECS:.1f}x طول الفيديو")
    print("MP4", mp4)
