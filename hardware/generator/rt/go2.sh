# reroutes only the sensor's nets on the existing board
: "${S:?set S to the work folder, see hardware/generator/README.md}"; cd "$(git rev-parse --show-toplevel)"; W=$S/rt/b; mkdir -p $W; export FR=$S/rt BRD=$W/pixelini.kicad_pcb ONLY=I2C_SCL,I2C_SDA,IMU_INT1,IMU_VDD,IMU_PWR,GND
cp $S/pro.bak $W/pixelini.kicad_pro; python3 $S/rt/incr.py $S ${SRC:-hardware/pixelini.kicad_pcb}
python3 $S/rt/dump.py $S/rt/in.txt && $S/rt/router $S/rt/in.txt $S/rt/out.txt $SEED; python3 $S/rt/load.py $S $S/rt/out.txt; cp $S/pro.bak $W/pixelini.kicad_pro; bash $S/drc2.sh
