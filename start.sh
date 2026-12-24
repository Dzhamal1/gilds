#!/bin/sh
cd "$(dirname "$0")" || exit 1
# Совместимость с историческими режимами; без указания режима запускается весь пилот.
modes=0
special=0
remaining=$#
while [ "$remaining" -gt 0 ]; do
    argument=$1
    shift
    case "$argument" in
        --part1) modes=$((modes + 1)) ;;
        --part[2-9]|--part1[0-3]) modes=$((modes + 1)); set -- "$@" "$argument" ;;
        --menu|--help|-h) special=1; set -- "$@" "$argument" ;;
        *) set -- "$@" "$argument" ;;
    esac
    remaining=$((remaining - 1))
done
if [ "$modes" -gt 1 ]; then
    printf '%s\n' 'Выберите только один режим (--part1 … --part13).' >&2
    exit 1
fi
if [ "$modes" -eq 0 ] && [ "$special" -eq 0 ]; then
    set -- --part13 "$@"
fi
exec python3 wizard.py "$@"
