#!/usr/bin/env sh
# Install the test requirements, then hold every library Home Assistant ships
# with to the exact version that Home Assistant release pins.
#
# pytest-homeassistant-custom-component pins homeassistant, but homeassistant's
# own dependencies (habluetooth, bleak, dbus-fast and so on) are only lower
# bounds on PyPI. A plain install picks up whatever is newest, which can be a
# version that Home Assistant itself never ran with. The plugin's fixtures are
# written against the pinned versions, so a new upstream release can break the
# suite with no change here (habluetooth 10 dropped recover_adapter in Dec 2026).
#
# Home Assistant core installs with its package_constraints.txt for the same
# reason. Reading it from the installed homeassistant keeps the pins in step
# with whatever version requirements_test.txt pulls in.
set -eu

cd "$(dirname "$0")/.."

python -m pip install -r requirements_test.txt
constraints="$(python -c 'import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"
python -m pip install -c "$constraints" -r requirements_test.txt
