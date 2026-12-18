import { animeRestoreShader } from "./animeRestoreShader.mjs";

// 원본 셰이더의 오프셋을 프레임 한 장의 텍셀 좌표로 한정한다.
const fullscreenTriangleShader = `#version 300 es
void main(){
  gl_Position=vec4(gl_VertexID==1?3.0:-1.0,gl_VertexID==2?3.0:-1.0,0,1);
}`;
const fragmentShaderHeader = `#version 300 es
precision highp float;
precision highp sampler2D;
uniform sampler2D originalImageTexture;
uniform sampler2D previousLayerTexture;
out vec4 finalPixelColor;
vec4 readLayerPixel(vec2 pixelOffset){
  ivec2 sourcePixel=ivec2(gl_FragCoord.xy)+ivec2(pixelOffset);
  return texelFetch(previousLayerTexture,clamp(sourcePixel,ivec2(0),textureSize(previousLayerTexture,0)-1),0);
}
`;
export const restorationPassShaders = animeRestoreShader
  .split("//!DESC")
  .slice(1)
  .map(
    (shaderPassSource) =>
      fragmentShaderHeader +
      shaderPassSource
        .slice(shaderPassSource.indexOf("#define"))
        .replace(/\w+_texOff/g, "readLayerPixel")
        .replace("MAIN_tex(MAIN_pos)", "texelFetch(originalImageTexture,ivec2(gl_FragCoord.xy),0)") +
      "\nvoid main(){finalPixelColor=hook();}",
  );

export function createFrameRestorer(frameWidthPixels, frameHeightPixels) {
  const shaderCanvasElement = document.createElement("canvas");
  const graphicsDeviceContext = shaderCanvasElement.getContext("webgl2", {
    failIfMajorPerformanceCaveat: true,
  });
  const releaseFrameRestorer = () => graphicsDeviceContext?.getExtension("WEBGL_lose_context")?.loseContext();
  if (!graphicsDeviceContext)
    throw Error("WebGL 2 가속을 사용할 수 없습니다. 그래픽 가속을 켜거나 CNN-S를 0%로 설정하세요.");
  const graphicsWebglApi = graphicsDeviceContext;
  function compileShaderStage(shaderStageType, shaderSourceText) {
    const shaderStageObject = graphicsWebglApi.createShader(shaderStageType);
    graphicsWebglApi.shaderSource(shaderStageObject, shaderSourceText);
    graphicsWebglApi.compileShader(shaderStageObject);
    if (!graphicsWebglApi.getShaderParameter(shaderStageObject, graphicsWebglApi.COMPILE_STATUS))
      throw Error(graphicsWebglApi.getShaderInfoLog(shaderStageObject));
    return shaderStageObject;
  }
  try {
    if (!graphicsWebglApi.getExtension("EXT_color_buffer_float"))
      throw Error("부동소수점 렌더링이 지원되지 않습니다. CNN-S를 0%로 설정하세요.");
    const vertexShaderStage = compileShaderStage(graphicsWebglApi.VERTEX_SHADER, fullscreenTriangleShader);
    const shaderPassPrograms = restorationPassShaders.map((fragmentShaderText) => {
      const shaderPassProgram = graphicsWebglApi.createProgram();
      graphicsWebglApi.attachShader(shaderPassProgram, vertexShaderStage);
      graphicsWebglApi.attachShader(
        shaderPassProgram,
        compileShaderStage(graphicsWebglApi.FRAGMENT_SHADER, fragmentShaderText),
      );
      graphicsWebglApi.linkProgram(shaderPassProgram);
      if (!graphicsWebglApi.getProgramParameter(shaderPassProgram, graphicsWebglApi.LINK_STATUS))
        throw Error(graphicsWebglApi.getProgramInfoLog(shaderPassProgram));
      return shaderPassProgram;
    });
    const frameLayerTextures = [
      graphicsWebglApi.RGBA8,
      graphicsWebglApi.RGBA32F,
      graphicsWebglApi.RGBA32F,
      graphicsWebglApi.RGBA8,
    ].map((textureStorageFormat) => {
      const frameLayerTexture = graphicsWebglApi.createTexture();
      graphicsWebglApi.bindTexture(graphicsWebglApi.TEXTURE_2D, frameLayerTexture);
      graphicsWebglApi.texStorage2D(
        graphicsWebglApi.TEXTURE_2D,
        1,
        textureStorageFormat,
        frameWidthPixels,
        frameHeightPixels,
      );
      graphicsWebglApi.texParameteri(
        graphicsWebglApi.TEXTURE_2D,
        graphicsWebglApi.TEXTURE_MIN_FILTER,
        graphicsWebglApi.NEAREST,
      );
      graphicsWebglApi.texParameteri(
        graphicsWebglApi.TEXTURE_2D,
        graphicsWebglApi.TEXTURE_MAG_FILTER,
        graphicsWebglApi.NEAREST,
      );
      return frameLayerTexture;
    });
    graphicsWebglApi.disable(graphicsWebglApi.DITHER);
    graphicsWebglApi.viewport(0, 0, frameWidthPixels, frameHeightPixels);
    graphicsWebglApi.bindFramebuffer(graphicsWebglApi.FRAMEBUFFER, graphicsWebglApi.createFramebuffer());
    function restoreFramePixels(originalFrameBytes) {
      graphicsWebglApi.activeTexture(graphicsWebglApi.TEXTURE0);
      graphicsWebglApi.bindTexture(graphicsWebglApi.TEXTURE_2D, frameLayerTextures[0]);
      graphicsWebglApi.texSubImage2D(
        graphicsWebglApi.TEXTURE_2D,
        0,
        0,
        0,
        frameWidthPixels,
        frameHeightPixels,
        graphicsWebglApi.RGBA,
        graphicsWebglApi.UNSIGNED_BYTE,
        new Uint8Array(
          originalFrameBytes.buffer,
          originalFrameBytes.byteOffset,
          originalFrameBytes.byteLength,
        ),
      );
      let previousTextureIndex = 0;
      for (const [shaderPassIndex, shaderPassProgram] of shaderPassPrograms.entries()) {
        const targetTextureIndex = [1, 2, 1, 3][shaderPassIndex];
        graphicsWebglApi.useProgram(shaderPassProgram);
        graphicsWebglApi.activeTexture(graphicsWebglApi.TEXTURE1);
        graphicsWebglApi.bindTexture(graphicsWebglApi.TEXTURE_2D, frameLayerTextures[previousTextureIndex]);
        graphicsWebglApi.uniform1i(
          graphicsWebglApi.getUniformLocation(shaderPassProgram, "previousLayerTexture"),
          1,
        );
        graphicsWebglApi.framebufferTexture2D(
          graphicsWebglApi.FRAMEBUFFER,
          graphicsWebglApi.COLOR_ATTACHMENT0,
          graphicsWebglApi.TEXTURE_2D,
          frameLayerTextures[targetTextureIndex],
          0,
        );
        if (
          graphicsWebglApi.checkFramebufferStatus(graphicsWebglApi.FRAMEBUFFER) !==
          graphicsWebglApi.FRAMEBUFFER_COMPLETE
        )
          throw Error("CNN-S 프레임 버퍼를 준비하지 못했습니다.");
        graphicsWebglApi.drawArrays(graphicsWebglApi.TRIANGLES, 0, 3);
        previousTextureIndex = targetTextureIndex;
      }
      const restoredFrameBytes = new Uint8Array(originalFrameBytes.length);
      graphicsWebglApi.readPixels(
        0,
        0,
        frameWidthPixels,
        frameHeightPixels,
        graphicsWebglApi.RGBA,
        graphicsWebglApi.UNSIGNED_BYTE,
        restoredFrameBytes,
      );
      if (graphicsWebglApi.isContextLost() || graphicsWebglApi.getError() !== graphicsWebglApi.NO_ERROR)
        throw Error("CNN-S 처리 실패. 프레임 크기 또는 GPU 상태를 확인하세요.");
      return restoredFrameBytes;
    }
    return { restoreFramePixels, releaseFrameRestorer };
  } catch (shaderCompileError) {
    releaseFrameRestorer();
    throw shaderCompileError;
  }
}
