#!/usr/bin/env bash
set -euo pipefail

require_elements() {
    local element
    for element in "$@"; do
        if ! gst-inspect-1.0 "$element" >/dev/null; then
            echo "Elemento GStreamer non disponibile: $element" >&2
            return 1
        fi
    done
}

if ! command -v gst-launch-1.0 >/dev/null || ! command -v gst-inspect-1.0 >/dev/null; then
    echo 'Installa gstreamer1.0-tools e i plugin indicati nella guida.' >&2
    exit 1
fi

# Legge la sorgente MJPEG del Rover senza aprire di nuovo il dispositivo.
path=${2:-usb1}
stream=http://127.0.0.1:8081/stream
rate=()
key_interval=15
if [[ ${1:-} == webrtc && "$path" != usb1 ]]; then
    if [[ ! "$path" =~ ^([a-z][a-z0-9_]*)-(2|4|15|30)$ ]]; then
        echo 'Percorso WebRTC non valido.' >&2
        exit 1
    fi
    camera=${BASH_REMATCH[1]}
    fps=${BASH_REMATCH[2]}
    stream="http://127.0.0.1:8080/camera/$camera/stream"
    case "$camera" in
        usb1) stream=http://127.0.0.1:8081/stream ;;
        usb2) stream=http://127.0.0.1:8082/stream ;;
    esac
    # Il flusso multipart MJPEG può arrivare senza FPS dichiarati.
    # Applica il limite sui fotogrammi decodificati prima dell'encoder H.264.
    rate=('!' videorate drop-only=true "max-rate=$fps" '!' "video/x-raw,framerate=$fps/1")
    key_interval=$(( (fps + 1) / 2 ))
fi

source=(souphttpsrc "location=$stream" is-live=true do-timestamp=true
    '!' multipartdemux '!' image/jpeg
    '!' queue max-size-buffers=1 max-size-bytes=0 max-size-time=0 leaky=downstream)

case ${1:-} in
    rtp-mjpeg)
        host=${2:?Indica l’indirizzo LAN del ricevitore.}
        port=${3:-5000}
        if [[ ! "$port" =~ ^[0-9]{1,5}$ ]] || (( 10#$port < 1 || 10#$port > 65535 )); then
            echo 'Porta RTP non valida.' >&2
            exit 1
        fi
        require_elements souphttpsrc multipartdemux queue jpegparse rtpjpegpay udpsink
        exec gst-launch-1.0 -e "${source[@]}" '!' jpegparse '!' rtpjpegpay pt=26 '!' udpsink "host=$host" "port=$port" sync=false
        ;;
    check|webrtc)
        case ${VIDEO_WEBRTC_ENCODER:-auto} in
            auto)
                if gst-inspect-1.0 v4l2h264enc >/dev/null 2>&1; then
                    encoder=v4l2h264enc
                else
                    encoder=x264enc
                fi
                ;;
            v4l2h264enc|x264enc) encoder=$VIDEO_WEBRTC_ENCODER ;;
            *) echo 'VIDEO_WEBRTC_ENCODER deve essere auto, v4l2h264enc o x264enc.' >&2; exit 1 ;;
        esac
        require_elements souphttpsrc multipartdemux queue videorate jpegdec videoconvert "$encoder" h264parse rtspclientsink
        default_bitrate=1000
        if [[ ${fps:-} == 2 ]]; then default_bitrate=250; fi
        bitrate=${VIDEO_WEBRTC_KBPS:-$default_bitrate}
        if [[ ! "$bitrate" =~ ^[1-9][0-9]{2,3}$ ]] || (( bitrate > 8000 )); then
            echo 'VIDEO_WEBRTC_KBPS deve essere compreso tra 100 e 8000.' >&2
            exit 1
        fi
        if [[ "$encoder" == v4l2h264enc ]]; then
            encode=(v4l2h264enc "extra-controls=controls,video_bitrate=$((bitrate * 1000)),repeat_sequence_header=1")
        else
            encode=(x264enc tune=zerolatency speed-preset=ultrafast bframes=0 "key-int-max=$key_interval" "bitrate=$bitrate")
        fi
        echo "Encoder WebRTC: $encoder · limite richiesto $bitrate kbit/s" >&2
        if [[ "$1" == check ]]; then exit 0; fi
        exec gst-launch-1.0 -e "${source[@]}" '!' jpegdec "${rate[@]}" '!' videoconvert '!' video/x-raw,format=I420 \
            '!' "${encode[@]}" '!' video/x-h264,profile=baseline '!' h264parse config-interval=-1 \
            '!' rtspclientsink "location=rtsp://127.0.0.1:8554/$path" protocols=tcp
        ;;
    *) echo "Uso: $0 check | webrtc | rtp-mjpeg IP_RICEVITORE [PORTA]" >&2; exit 1 ;;
esac
