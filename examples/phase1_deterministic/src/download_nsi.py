import urllib.request
import ssl
import sys
from pathlib import Path

def download_nsi():
    url = "https://nsi.sec.usace.army.mil/nsiapi/structures?fips=48201"
    
    # Resolve target output path relative to this script
    script_dir = Path(__file__).resolve().parent
    out_dir = script_dir.parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "nsi_houston.geojson"
    
    print(f"Downloading NSI structures for FIPS 48201 (Harris County)...")
    print(f"Source URL: {url}")
    print(f"Target Path: {out_path}")
    
    # Disable SSL verification to bypass Windows trust store issues
    ctx = ssl._create_unverified_context()
    
    try:
        with urllib.request.urlopen(url, context=ctx) as req:
            total_bytes = 0
            with open(out_path, "wb") as f:
                while True:
                    chunk = req.read(1024 * 1024)  # 1MB chunk
                    if not chunk:
                        break
                    f.write(chunk)
                    total_bytes += len(chunk)
                    print(f"Downloaded {total_bytes / (1024 * 1024):.2f} MB...", end="\r", flush=True)
            print(f"\nDownload completed successfully! Total size: {total_bytes / (1024 * 1024):.2f} MB")
    except Exception as e:
        print(f"\nError occurred during download: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    download_nsi()
