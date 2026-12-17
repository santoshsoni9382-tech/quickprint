import os, time, tempfile, subprocess, requests, logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
SERVER = os.getenv("SERVER_URL", "").rstrip("/")
KEY = os.getenv("AGENT_KEY", "")
SUMATRA = os.getenv("SUMATRA_EXE", r"C:\Program Files\SumatraPDF\SumatraPDF.exe")
PRINTER = os.getenv("PRINTER_NAME", "")  # Empty = Windows default printer
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "5"))
WORK = Path(os.getenv("AGENT_WORK_DIR", Path.home() / "QRPrintAgent"))
WORK.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

def report(job_id, status, error=""):
    try:
        requests.post(f"{SERVER}/api/agent/jobs/{job_id}/status",
          headers={"X-Agent-Key": KEY}, json={"status":status,"error":error}, timeout=20)
    except Exception:
        logging.exception("Could not report job status")

def print_job(job):
    job_id=job["id"]
    try:
        r=requests.get(f"{SERVER}/api/agent/jobs/{job_id}/file",
          headers={"X-Agent-Key":KEY}, timeout=60)
        r.raise_for_status()
        pdf=WORK/f"{job_id}.pdf"
        pdf.write_bytes(r.content)
        if not Path(SUMATRA).exists():
            raise RuntimeError(f"SumatraPDF not found: {SUMATRA}")
        settings=f"{job['pages']}x{int(job['copies'])}"
        # SumatraPDF accepts page ranges and copies in print-settings.
        cmd=[SUMATRA,"-silent","-print-settings",settings]
        if PRINTER: cmd += ["-print-to",PRINTER]
        else: cmd += ["-print-to-default"]
        cmd.append(str(pdf))
        logging.info("Sending job %s to printer",job_id)
        result=subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or f"Sumatra exit {result.returncode}")[:400])
        report(job_id,"completed")
        logging.info("Job %s submitted to Windows printer",job_id)
    except Exception as e:
        logging.exception("Print job failed")
        report(job_id,"failed",str(e))
    finally:
        try: (WORK/f"{job_id}.pdf").unlink(missing_ok=True)
        except: pass

def main():
    if not SERVER or not KEY:
        raise SystemExit("Set SERVER_URL and AGENT_KEY in agent .env")
    logging.info("QR Print Agent started. Server: %s",SERVER)
    while True:
        try:
            r=requests.get(f"{SERVER}/api/agent/jobs",headers={"X-Agent-Key":KEY},timeout=25)
            r.raise_for_status()
            for job in r.json().get("jobs",[]): print_job(job)
        except Exception:
            logging.exception("Server connection failed")
        time.sleep(POLL_SECONDS)

if __name__=="__main__": main()
