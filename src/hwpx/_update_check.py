# SPDX-License-Identifier: Apache-2.0
"""설치된 python-hwpx가 PyPI 최신 버전보다 뒤처졌으면 한 줄로 알린다.

에이전트는 이미 깔린 버전으로 일하고, 새 버전이 나온 것을 알 길이 없다. 그래서
``import hwpx`` 때 표준 오류에 한 줄을 쓴다. 에이전트는 그 줄을 읽고 올린다.

지키는 것:

- **import를 막지 않는다.** import는 데몬 스레드 하나를 띄울 뿐이고, 이 모듈도 그 스레드가
  읽는다(import 경로에 들지 않는다, ``tests/data/import_breadth.json``). 설치된 버전 읽기
  (``importlib.metadata``), 캐시 읽기, PyPI 조회는 그 스레드가 하고, 조회 결과는 캐시에
  적혀 다음 실행부터 쓰인다. 프로세스가 끝날 때 스레드가 아직 돌고 있으면 최대
  :data:`_EXIT_WAIT_SECONDS` 초만 기다린다(조회는 하루에 한 번뿐이다).
- **하루에 한 번만 조회한다.** 성공하든 실패하든 시도 시각을 적어 두고
  :data:`CHECK_INTERVAL_SECONDS` 안에는 다시 조회하지 않는다. 오프라인이어도 조용하다.
- **아무것도 실패시키지 않는다.** 이 모듈에서 난 예외는 밖으로 나가지 않는다.
- **보내는 것은 PyPI 공개 JSON에 대한 GET 한 번뿐이다.** 문서나 사용 정보는 보내지 않는다.
- **끌 수 있다.** ``HWPX_NO_UPDATE_CHECK=1``. ``CI`` 가 설정된 곳과 개발 설치
  (버전이 ``X.Y.Z`` 꼴이 아닌 설치)에서는 스스로 꺼진다.

경고(``warnings.warn``)가 아니라 표준 오류에 직접 쓴다. ``-W error`` 로 도는 테스트가
새 릴리스가 나올 때마다 import에서 깨지면 안 되기 때문이다.

python-hwpx-automation도 자기 배포판 이름으로 같은 캐시를 쓴다(:func:`notify_if_outdated`
의 ``distribution``). 이 모듈은 공개 API가 아니다.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

__all__: list[str] = []

DISABLE_ENV = "HWPX_NO_UPDATE_CHECK"
CACHE_DIR_ENV = "HWPX_UPDATE_CHECK_CACHE_DIR"
CHECK_INTERVAL_SECONDS = 24 * 60 * 60
_FETCH_TIMEOUT_SECONDS = 2.0
_EXIT_WAIT_SECONDS = 2.0
_RELEASE = re.compile(r"\d+(?:\.\d+)*")
_TRUTHY = {"1", "true", "yes", "on"}

_notified: set[str] = set()
_lock = threading.Lock()


def _parse(version: object) -> tuple[int, ...] | None:
    """``7.3.2`` -> ``(7, 3, 2)``. 시험판·개발판·로컬 버전은 ``None`` (비교하지 않는다)."""
    if not isinstance(version, str) or not _RELEASE.fullmatch(version.strip()):
        return None
    return tuple(int(part) for part in version.strip().split("."))


def _disabled() -> bool:
    if os.environ.get(DISABLE_ENV, "").strip().casefold() in _TRUTHY:
        return True
    return bool(os.environ.get("CI", "").strip())


def _cache_path() -> Path:
    override = os.environ.get(CACHE_DIR_ENV, "").strip()
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "python-hwpx"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "python-hwpx"
    return base / "update-check.json"


def _read_cache(path: Path) -> dict[str, dict[str, object]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items() if isinstance(value, dict)}


def _write_entry(path: Path, distribution: str, entry: dict[str, object]) -> None:
    """다른 배포판의 칸은 그대로 두고 한 칸만 바꿔 원자적으로 쓴다."""
    data = _read_cache(path)
    data[distribution] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, path)


def _fetch_latest(distribution: str) -> str | None:
    from urllib.request import Request, urlopen

    request = Request(
        f"https://pypi.org/pypi/{distribution}/json",
        headers={"Accept": "application/json", "User-Agent": "python-hwpx-update-check"},
    )
    with urlopen(request, timeout=_FETCH_TIMEOUT_SECONDS) as response:
        payload = json.load(response)
    version = payload["info"]["version"]
    return version if _parse(version) is not None else None


def _refresh(path: Path, distribution: str, previous: dict[str, object]) -> None:
    entry: dict[str, object] = {"checked_at": time.time()}
    if isinstance(previous.get("latest"), str):
        entry["latest"] = previous["latest"]
    try:
        # 시도 시각을 먼저 적는다. 조회가 끝나기 전에 프로세스가 끝나도 하루에 한 번만 시도한다.
        _write_entry(path, distribution, entry)
        latest = _fetch_latest(distribution)
        if latest is not None:
            entry["latest"] = latest
            _write_entry(path, distribution, entry)
    except Exception:  # noqa: BLE001 - 버전 확인은 어떤 이유로도 사용자의 작업을 깨지 않는다
        return


def _message(distribution: str, installed: str, latest: str, upgrade: str) -> str:
    line = (
        f"[{distribution}] 새 버전이 있습니다: {latest} (설치된 버전 {installed}). "
        f"올리기: {upgrade}"
    )
    installed_parts, latest_parts = _parse(installed), _parse(latest)
    if installed_parts and latest_parts and installed_parts[0] != latest_parts[0]:
        line += " (주 버전이 바뀌므로 변경 로그의 이주 안내를 먼저 보세요.)"
    return f"{line} | 이 안내 끄기: {DISABLE_ENV}=1"


def outdated(distribution: str, installed: str) -> str | None:
    """캐시만 보고, ``installed`` 보다 새 버전이 알려져 있으면 그 버전을 돌려준다. 조회하지 않는다."""
    try:
        current = _parse(installed)
        if current is None:
            return None
        latest = _read_cache(_cache_path()).get(distribution, {}).get("latest")
        latest_parts = _parse(latest)
        if latest_parts is None or latest_parts <= current:
            return None
        return str(latest)
    except Exception:  # noqa: BLE001
        return None


def _run(
    distribution: str,
    installed: str | Callable[[], str],
    upgrade: str | None,
    stream: TextIO | None,
) -> None:
    try:
        if callable(installed):
            installed = installed()
        if _parse(installed) is None:
            return
        path = _cache_path()
        entry = _read_cache(path).get(distribution, {})
        latest = outdated(distribution, installed)
        if latest is not None:
            target = stream if stream is not None else sys.stderr
            if target is not None:
                command = upgrade or f"pip install -U {distribution}"
                print(_message(distribution, installed, latest, command), file=target, flush=True)
        checked_at = entry.get("checked_at")
        if (
            isinstance(checked_at, (int, float))
            and 0 <= time.time() - checked_at < CHECK_INTERVAL_SECONDS
        ):
            return
        _refresh(path, distribution, entry)
    except Exception:  # noqa: BLE001 - 버전 확인은 어떤 이유로도 사용자의 작업을 깨지 않는다
        return


def check_now(
    distribution: str,
    installed: str | Callable[[], str],
    *,
    upgrade: str | None = None,
    stream: TextIO | None = None,
) -> None:
    """:func:`notify_if_outdated` 가 하는 일을 부른 스레드에서 한다(``hwpx/__init__`` 의 스레드가 부른다)."""
    try:
        if _disabled():
            return
        with _lock:
            if distribution in _notified:
                return
            _notified.add(distribution)
        _run(distribution, installed, upgrade, stream)
    except Exception:  # noqa: BLE001
        return


def notify_if_outdated(
    distribution: str,
    installed: str | Callable[[], str],
    *,
    upgrade: str | None = None,
    stream: TextIO | None = None,
) -> threading.Thread | None:
    """뒤처졌으면 표준 오류에 한 줄 쓰고, 조회한 지 하루가 넘었으면 다시 조회한다.

    부르는 쪽은 기다리지 않는다. 설치된 버전을 읽는 일(``installed`` 가 함수면 그 호출)부터
    모두 데몬 스레드에서 한다. 프로세스가 끝날 때 그 스레드를 최대
    :data:`_EXIT_WAIT_SECONDS` 초 기다리므로, 곧바로 끝나는 스크립트에서도 안내가 나온다.
    꺼져 있거나 이 프로세스에서 이미 한 배포판이면 ``None``.
    """
    try:
        if _disabled():
            return None
        with _lock:
            if distribution in _notified:
                return None
            _notified.add(distribution)
        worker = threading.Thread(
            target=_run,
            args=(distribution, installed, upgrade, stream),
            name=f"hwpx-update-check-{distribution}",
            daemon=True,
        )
        worker.start()
        atexit.register(worker.join, _EXIT_WAIT_SECONDS)
        return worker
    except Exception:  # noqa: BLE001
        return None
