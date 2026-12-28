"""Download the outside data and cut it to size.

    uv run python scripts/fetch_data.py seafloor
    uv run python scripts/fetch_data.py dart

seafloor: ETOPO 2022 (60 arc-seconds, bedrock) from NOAA, only the part between
5 S and 62 N, 120 E and 60 W, averaged to 0.125 degrees: data/seafloor.npz.
dart: the pressure records of six DART buoys during the tsunami of 11 March 2011
from NOAA, tide removed, one height per minute: data/dart_2011.csv.
The downloads stay in data/raw/ and are not fetched twice. data/raw.sha256 knows
what they have to be: a file that differs is an error.
"""

import argparse
import datetime
import hashlib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
ETOPO = (
    "https://www.ngdc.noaa.gov/thredds/dodsC/global/ETOPO2022/60s/"
    "60s_bed_elev_netcdf/ETOPO_2022_v1_60s_N90W180_bed.nc"
)
# The raw grid has 60 cells per degree, from 90 S and 180 W, centres at half
# cells. Rows 5100 to 9119 are 5 S to 62 N.
ROWS = (5100, 9120)
COLUMNS = ((18000, 21600), (0, 7200))  # 120 E to 180, then 180 to 60 W
BAND = 670  # rows per request


CHECKSUMS = ROOT / "data" / "raw.sha256"
LARGEST = 100_000_000  # bytes; the files have 10 to 20 million


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as reply:
        body = reply.read(LARGEST + 1)
    if len(body) > LARGEST:
        raise RuntimeError(f"{url} is too large")
    return body


def verify(path: Path, checksums: Path = CHECKSUMS) -> None:
    """Raise RuntimeError if a download is not the file the results rest on."""
    lines = checksums.read_text(encoding="utf-8").splitlines()
    known = {name: digest for digest, name in (line.split() for line in lines)}
    if hashlib.sha256(path.read_bytes()).hexdigest() != known.get(path.name):
        raise RuntimeError(f"{path.name} is not the file of data/raw.sha256")


def _block(rows: tuple[int, int], columns: tuple[int, int]) -> np.ndarray:
    """One rectangle of the raw grid, kept in data/raw/."""
    (j0, j1), (i0, i1) = rows, columns
    shape = (j1 - j0, i1 - i0)
    path = RAW / f"etopo_{j0}_{j1}_{i0}_{i1}.npy"
    if not path.exists():
        url = f"{ETOPO}.dods?z.z%5B{j0}:1:{j1 - 1}%5D%5B{i0}:1:{i1 - 1}%5D"
        body = _download(url)
        # OPeNDAP: a text header, "Data:", the length twice, big-endian floats
        data = body[body.index(b"\nData:\n") + 7 :]
        size = shape[0] * shape[1]
        if len(data) != 8 + 4 * size:
            raise RuntimeError(f"{path.name}: {len(data)} bytes, not {8 + 4 * size}")
        np.save(path, np.frombuffer(data, ">f4", size, 8).reshape(shape).astype("f4"))
        print(f"{path.name} downloaded", flush=True)
    verify(path)
    return np.load(path)


def average(raw: np.ndarray) -> np.ndarray:
    """Means over 7.5 x 7.5 raw cells, the size of a 0.125 degree cell.

    Every raw cell is split into 2 x 2 quarters, so a cell on the border
    between two coarse cells counts half in each.
    """
    ny, nx = raw.shape
    halves = np.repeat(raw.astype(np.float64), 2, axis=0)
    rows = halves.reshape(2 * ny // 15, 15, nx).mean(axis=1)
    halves = np.repeat(rows, 2, axis=1)
    return halves.reshape(rows.shape[0], 2 * nx // 15, 15).mean(axis=2)


def seafloor() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    bands = [(j, j + BAND) for j in range(*ROWS, BAND)]
    jobs = [(band, columns) for band in bands for columns in COLUMNS]
    with ThreadPoolExecutor(4) as pool:
        blocks = list(pool.map(lambda job: _block(*job), jobs))
    raw = np.block([[blocks[2 * k], blocks[2 * k + 1]] for k in range(len(bands))])
    if not (np.isfinite(raw).all() and raw.min() > -12_000 and raw.max() < 9_000):
        raise RuntimeError("the raw sea floor has gaps")
    z = np.rint(average(raw)).astype(np.int16)
    np.savez_compressed(ROOT / "data" / "seafloor.npz", z=z)
    print(f"data/seafloor.npz: {z.shape}, sea share {(z < 0).mean():.3f}")


DART = "https://www.ngdc.noaa.gov/hazard/data/DART/20110311_honshu/"
DART_STATIONS = ("21418", "21401", "21413", "51407", "46404", "46411")
EARTHQUAKE = datetime.datetime(2011, 3, 11, 5, 46, 24)  # UTC, USGS
FILL = 9999.0
MINUTES = np.arange(-60, 901)


def one_per_minute(minutes: np.ndarray, heights: np.ndarray) -> np.ndarray:
    """The running median over five minutes at every whole minute, minus the
    median of the hour before the earthquake: the buoys have offsets."""
    curve = [np.median(heights[np.abs(minutes - m) <= 2.5]) for m in MINUTES]
    return np.array(curve) - np.median(curve[:60])


def dart() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    lines = ["station,minute,height_m"]
    for station in DART_STATIONS:
        path = RAW / f"dart{station}_20110301to20110320_meter.txt"
        if not path.exists():
            path.write_bytes(_download(DART + path.name))
        verify(path)
        # day of year, year, month, day, hour, minute, second, raw, tide, residual
        rows = np.loadtxt(path, comments="#")
        rows = rows[(rows[:, 1:] != FILL).all(axis=1)]
        minutes = np.array(
            [
                (datetime.datetime(*map(int, row[1:7])) - EARTHQUAKE).total_seconds()
                for row in rows
            ]
        )
        curve = one_per_minute(minutes / 60, rows[:, 9])
        if not np.isfinite(curve).all():
            raise RuntimeError(f"{station}: the record has gaps")
        lines += [f"{station},{m},{h:.4f}" for m, h in zip(MINUTES, curve, strict=True)]
    path = ROOT / "data" / "dart_2011.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{path.name}: {len(DART_STATIONS)} stations, {len(MINUTES)} minutes each")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["seafloor", "dart"])
    {"seafloor": seafloor, "dart": dart}[parser.parse_args().what]()
