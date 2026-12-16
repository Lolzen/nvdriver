#!/bin/bash
# ffmpeg check for NVDEC and NVENC (nvdiag case 17; runs as the desktop user, no window).
# Usage: ffmpeg_check.sh VIDEO OUTDIR
# Writes OUTDIR/ffmpeg_check.txt (one OK/FAIL/SKIP/INFO line per check, then RESULT) and OUTDIR/ff-*.log.
# Decoding is checked bit for bit: H.264/HEVC/AV1 decoding is exact, so the frames decoded on the GPU (NVDEC through
# -hwaccel cuda and through the *_cuvid decoder) must have the same MD5 per frame as the software decoder.
# Encoding: NVENC encodes a synthetic 1080p60 picture; the result must decode in software with all frames and a PSNR
# against the source of at least 40 dB (libx264 at 20 Mbit/s gives ~50 dB, lossless gives inf; a broken encode is far
# below). The PSNR pairs frames by index: Matroska stores milliseconds, so 1/60 s timestamps are rounded and pairing by
# time would match every third frame with its neighbour (~31 dB even for a lossless file). Last, a transcode that
# stays in GPU memory (NVDEC -> NVENC). Video files go to a temporary directory and are deleted; only logs and MD5 lists stay.
V="$1"; O="$2"
N=300
PSNR_MIN=40
SRC="testsrc2=size=1920x1080:rate=60,format=yuv420p"
R="$O/ffmpeg_check.txt"
: > "$R"
fails=0
say() { echo "$*" | tee -a "$R"; }
ok() { say "OK   $*"; }
bad() { say "FAIL $*"; fails=$((fails + 1)); }
skip() { say "SKIP $*"; }
ff() { timeout 120 ffmpeg -hide_banner -nostdin -y "$@"; }

if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    say "SKIP ffmpeg/ffprobe nicht installiert"; say "RESULT SKIP"; exit 0
fi
W=$(mktemp -d /tmp/nvrs-ffmpeg.XXXXXX) || exit 1
trap 'rm -rf "$W"' EXIT

{
    ffmpeg -hide_banner -version | head -n 1
    echo "--- hwaccels"; ffmpeg -hide_banner -hwaccels 2>&1 | tail -n +2
    echo "--- nvenc encoders"; ffmpeg -hide_banner -encoders 2>/dev/null | grep -E 'nvenc'
    echo "--- cuvid decoders"; ffmpeg -hide_banner -decoders 2>/dev/null | grep -E 'cuvid'
} > "$O/ffmpeg-caps.txt" 2>&1
say "INFO $(head -n 1 "$O/ffmpeg-caps.txt")"

# hash column of a framemd5 file (one line per frame)
hashes() { grep -v '^#' "$1" | awk -F', *' '{print $NF}'; }
same_frames() { # NAME FILE: compare with the software reference
    local n
    n=$(hashes "$2" | wc -l)
    if [ "$n" -ne "$REFN" ]; then bad "$1: $n Bilder (Referenz $REFN)"; return; fi
    if cmp -s <(hashes "$W/sw.md5") <(hashes "$2"); then ok "$1: $n Bilder bitgleich mit Software"
    else bad "$1: $(diff <(hashes "$W/sw.md5") <(hashes "$2") | grep -c '^>') von $n Bildern weichen ab"; fi
}

# 1. decoding
if [ -f "$V" ]; then
    codec=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$V")
    say "INFO Testvideo: $(basename "$V"), Codec $codec"
    ff -i "$V" -map 0:v:0 -frames:v $N -vf format=yuv420p -f framemd5 "$W/sw.md5" > "$O/ff-sw.log" 2>&1
    REFN=$(hashes "$W/sw.md5" | wc -l)
    if [ "$REFN" -eq 0 ]; then
        bad "Software-Referenz: keine Bilder (ff-sw.log)"
    else
        # frames stay in CUDA memory; hwdownload fails if NVDEC did not deliver them, so no silent fallback
        ff -v verbose -hwaccel cuda -hwaccel_output_format cuda -i "$V" -map 0:v:0 -frames:v $N \
            -vf hwdownload,format=nv12,format=yuv420p -f framemd5 "$W/nvdec.md5" > "$O/ff-nvdec.log" 2>&1
        rc=$?
        if [ $rc -ne 0 ]; then bad "NVDEC (-hwaccel cuda): rc $rc (ff-nvdec.log)"
        else same_frames "NVDEC (-hwaccel cuda)" "$W/nvdec.md5"; fi
        cp "$W/nvdec.md5" "$O/nvdec.md5" 2>/dev/null
        if grep -q "${codec}_cuvid" "$O/ffmpeg-caps.txt"; then
            ff -c:v "${codec}_cuvid" -i "$V" -map 0:v:0 -frames:v $N -vf format=yuv420p \
                -f framemd5 "$W/cuvid.md5" > "$O/ff-cuvid.log" 2>&1
            rc=$?
            if [ $rc -ne 0 ]; then bad "${codec}_cuvid: rc $rc (ff-cuvid.log)"
            else same_frames "${codec}_cuvid" "$W/cuvid.md5"; fi
        else
            skip "${codec}_cuvid: nicht in diesem ffmpeg"
        fi
        cp "$W/sw.md5" "$O/sw.md5"
    fi
else
    skip "Dekodieren: Testvideo $V fehlt"
fi

# 2. encoding
for enc in h264_nvenc hevc_nvenc av1_nvenc; do
    if ! grep -q "$enc" "$O/ffmpeg-caps.txt"; then skip "$enc: nicht in diesem ffmpeg"; continue; fi
    out="$W/$enc.mkv"
    ff -f lavfi -i "$SRC" -frames:v $N -c:v "$enc" -preset p4 -b:v 20M "$out" > "$O/ff-$enc.log" 2>&1
    rc=$?
    if [ $rc -ne 0 ]; then bad "$enc: rc $rc (ff-$enc.log)"; continue; fi
    frames=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$out")
    psnr=$(ff -i "$out" -f lavfi -i "$SRC" -frames:v $N \
        -lavfi "[0:v]settb=1/60,setpts=N[a];[1:v]settb=1/60,setpts=N[b];[a][b]psnr" -f null - 2>&1 |
        grep -oE 'average:[0-9.inf]+' | tail -n 1 | cut -d: -f2)
    if [ "$frames" = "$N" ] && [ -n "$psnr" ] && awk -v p="$psnr" -v m=$PSNR_MIN 'BEGIN{exit !(p=="inf" || p+0>=m)}'
    then ok "$enc: $frames Bilder, PSNR $psnr dB, $(stat -c %s "$out") Bytes"
    else bad "$enc: Bilder ${frames:-?} (soll $N), PSNR ${psnr:-?} dB (soll >= $PSNR_MIN)"; fi
done

# 3. transcode in GPU memory: NVDEC -> NVENC
if [ -f "$V" ] && grep -q hevc_nvenc "$O/ffmpeg-caps.txt"; then
    out="$W/transcode.mkv"
    ff -hwaccel cuda -hwaccel_output_format cuda -i "$V" -map 0:v:0 -frames:v $N -c:v hevc_nvenc -preset p4 \
        "$out" > "$O/ff-transcode.log" 2>&1
    rc=$?
    frames=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 \
        "$out" 2>/dev/null)
    if [ $rc -eq 0 ] && [ "${frames:-0}" -gt 0 ]; then ok "Transcode NVDEC -> hevc_nvenc: $frames Bilder"
    else bad "Transcode NVDEC -> hevc_nvenc: rc $rc, Bilder ${frames:-?} (ff-transcode.log)"; fi
else
    skip "Transcode: Testvideo oder hevc_nvenc fehlt"
fi

say "RESULT $([ $fails -eq 0 ] && echo PASS || echo "FAIL ($fails)")"
[ $fails -eq 0 ]
