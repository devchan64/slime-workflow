import { Muxer, ArrayBufferTarget } from 'webm-muxer';
const encoderCodecName = 'vp8';
const containerCodecName = 'V_VP8';
const videoFormatType = 'video/webm';
const microsecondsPerSecond = 1000000;
const maximumQueueLength = 6;

// 매 프레임에 원본 시각을 부여한다. 캔버스 크기 변경이나 프레임 누락 시 부분 영상을 내보내지 않는다.
export async function encodeStudioVideo(
  studioCanvasElement,
  studioSceneRenderer,
  motionReviewMetrics,
  viewDisplaySettings,
  updateFrameProgress,
) {
  if (!window.VideoEncoder || !window.VideoFrame)
    throw new Error('WebCodecs를 지원하는 로컬 Chrome에서 영상을 저장하세요.');
  const { fps: sourceFrameRate, frames: motionFrameCount } = motionReviewMetrics;
  const { width: videoPixelWidth, height: videoPixelHeight } = studioCanvasElement;
  const videoEncoderOptions = {
    codec: encoderCodecName,
    width: videoPixelWidth,
    height: videoPixelHeight,
    framerate: sourceFrameRate,
    bitrate: 5000000,
  };
  const encoderSupportResult = await VideoEncoder.isConfigSupported(videoEncoderOptions);
  if (!encoderSupportResult.supported) throw new Error('이 화면 크기에서 VP8 인코더를 사용할 수 없습니다.');
  const webmVideoMuxer = new Muxer({
    target: new ArrayBufferTarget(),
    video: {
      codec: containerCodecName,
      width: videoPixelWidth,
      height: videoPixelHeight,
      frameRate: sourceFrameRate,
    },
  });
  let videoEncodingError,
    writtenFrameCount = 0;
  const studioVideoEncoder = new VideoEncoder({
    output(encodedVideoChunk, encodedVideoMetadata) {
      try {
        webmVideoMuxer.addVideoChunk(encodedVideoChunk, encodedVideoMetadata);
        writtenFrameCount++;
      } catch (encoderFailureReason) {
        videoEncodingError = encoderFailureReason;
      }
    },
    error(encoderFailureReason) {
      videoEncodingError = encoderFailureReason;
    },
  });
  try {
    studioVideoEncoder.configure(videoEncoderOptions);
    const frameDurationMicroseconds = microsecondsPerSecond / sourceFrameRate;
    for (let currentItemIndex = 0; currentItemIndex < motionFrameCount; currentItemIndex++) {
      if (videoEncodingError) throw videoEncodingError;
      if (videoPixelWidth !== studioCanvasElement.width || videoPixelHeight !== studioCanvasElement.height)
        throw new Error('화면 크기가 변경됐습니다. 크기를 유지한 채 다시 내보내세요.');
      studioSceneRenderer.showStudioFrame(currentItemIndex, viewDisplaySettings);
      const encodedVideoFrame = new VideoFrame(studioCanvasElement, {
        timestamp: currentItemIndex * frameDurationMicroseconds,
        duration: frameDurationMicroseconds,
      });
      try {
        studioVideoEncoder.encode(encodedVideoFrame, {
          keyFrame: currentItemIndex % sourceFrameRate === 0,
        });
      } finally {
        encodedVideoFrame.close();
      }
      updateFrameProgress(currentItemIndex + 1);
      if (studioVideoEncoder.encodeQueueSize >= maximumQueueLength) await studioVideoEncoder.flush();
      if (currentItemIndex % 4 === 0)
        await new Promise((resolveNextFrame) => requestAnimationFrame(resolveNextFrame));
    }
    await studioVideoEncoder.flush();
    if (videoEncodingError) throw videoEncodingError;
    if (writtenFrameCount !== motionFrameCount) throw new Error('인코딩한 프레임 수가 다릅니다.');
    webmVideoMuxer.finalize();
    return new Blob([webmVideoMuxer.target.buffer], {
      type: videoFormatType,
    });
  } finally {
    if (studioVideoEncoder.state !== 'closed') studioVideoEncoder.close();
  }
}
