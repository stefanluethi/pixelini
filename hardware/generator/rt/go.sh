S=/tmp/claude-1000/s/544589273962/scratchpad; cd /home/stefan/embedded/weartube; W=$S/rt/b; mkdir -p $W; export FR=$S/rt PLANE2=1 BRD=$W/pixelini.kicad_pcb
cp $S/pro.bak $W/pixelini.kicad_pro; python3 $S/place.py $S; cp $S/pro.bak $W/pixelini.kicad_pro; python3 $S/route1.py $S >/dev/null 2>&1
python3 $S/rt/dump.py $S/rt/in.txt && $S/rt/router $S/rt/in.txt $S/rt/out.txt $SEED; python3 $S/rt/load.py $S $S/rt/out.txt; cp $S/pro.bak $W/pixelini.kicad_pro; bash $S/drc2.sh
