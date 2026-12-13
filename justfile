build:
    ./scripts/build.sh

check: build
    python3 -B scripts/check_navigation.py
