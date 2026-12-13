#!/bin/sh
# Build a local, network-free FFmpeg + FFprobe pair from upstream source.
set -eu
cd "$(dirname "$0")/.."
mkdir -p .build
cd .build
test -f ffmpeg.tar.xz || curl -fLSs 'https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz' -o ffmpeg.tar.xz
echo "05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41  ffmpeg.tar.xz" | shasum -a 256 -c -
test -f ffmpeg-8.0.1/configure || tar xf ffmpeg.tar.xz
export MACOSX_DEPLOYMENT_TARGET=11.0
revision=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
test -f x264.tar.gz || curl -fLSs --retry 2 "https://codeload.github.com/mirror/x264/tar.gz/$revision" -o x264.tar.gz
echo "cd71a7515b0e9a012e1ac9b1f8415bebcaf6fc97d4db32286642ac4c0fbe24f9  x264.tar.gz" | shasum -a 256 -c -
test -f "x264-$revision/configure" || tar xf x264.tar.gz
prefix="$PWD/x264-arm64"
mkdir -p "$prefix" macbin
(
    cd "x264-$revision"
    ./configure --prefix="$prefix" --enable-static --disable-cli --enable-pic
    make -j8
    make install
    cp COPYING "$prefix/"
)
cd ffmpeg-8.0.1
if test -f ffbuild/config.mak; then make distclean; fi
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
export PKG_CONFIG_PATH=""
./configure --disable-autodetect --disable-network --disable-doc --disable-debug --disable-ffplay --disable-avdevice --disable-shared --enable-static --disable-everything --enable-gpl --enable-libx264 --enable-zlib --enable-pthreads --enable-ffmpeg --enable-ffprobe --enable-swscale --enable-swresample --enable-avfilter --enable-filters --enable-protocol=file,pipe,fd --enable-demuxer=pcm_f32le,pcm_s16le,mov,mp3,wav,aac,flac,ogg,aiff,matroska,caf,image2,image2pipe --enable-muxer=mp4,mov,ipod,wav,image2,image2pipe,rawvideo,pcm_f32le,pcm_s16le,null,adts --enable-parser=h264,hevc,av1,vp9,mpeg4video,mpegaudio,aac,flac,opus,ac3 --enable-decoder=h264,hevc,av1,prores,mpeg4,vp8,vp9,mjpeg,png,aac,aac_fixed,ac3,eac3,mp3,mp3float,flac,opus,vorbis,alac,pcm_s16le,pcm_s16be,pcm_s24le,pcm_s24be,pcm_s32le,pcm_f32le,pcm_f64le,rawvideo --enable-encoder=libx264,aac,mjpeg,png,rawvideo,pcm_s16le,pcm_s24le,pcm_f32le,wrapped_avframe --enable-bsf=aac_adtstoasc,extract_extradata,h264_mp4toannexb,hevc_mp4toannexb
make -j8 ffmpeg ffprobe
cp ffmpeg ffprobe ../macbin/
otool -L ../macbin/*
