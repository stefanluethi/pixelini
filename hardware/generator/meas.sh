#!/bin/bash
# meas.sh outfile clips... : flash each clip, measure average current
N=440089485; out=$1; shift; : > $out
for c in "$@"; do
 commander flash $c --address 0x10000 --serialno $N >$out.log 2>&1 || { echo "flash failed $c"; tail -3 $out.log; continue; }
 sleep 0.4
 ma=$(commander aem measure --windowlength 2000 --serialno $N 2>&1 | awk '/mA/{print $3}')
 echo "$(basename $c .bin) $ma" | tee -a $out
done
