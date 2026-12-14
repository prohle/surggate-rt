#!/bin/sh
cd "$1" || exit 1
i=0
while read rule policy path rate fault delay load; do
    i=$((i+1))
    echo "CASE $i"
    ./sg "$rule" "$policy" "$path" "$rate" "$fault" "$delay" "$load" </dev/null
    echo "RESULT $?"
done <cases.txt
