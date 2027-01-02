import { Vector3 } from 'three';
import { bindIris, irisFragment, irisVaryings, irisVertex } from './IrisOptics.mjs';
import { sectionMaterials } from './SectionReview.mjs';
import { guideMode, guideShader, guideUniforms, surfaceGuides } from './SurfaceGuides.mjs';
import { portraitParts, portraitPartForName, portraitModes } from './PortraitReview.mjs';
export const studioReviewShaders = ['기존 조명', '기본색', '툰 음영', '법선', '윤곽', ...Object.values(surfaceGuides).map(({ label }) => label)];
export const irisMode = studioReviewShaders.length;
studioReviewShaders.push('홍채 굴절 비교');
export const insetIrisMode = studioReviewShaders.length;
studioReviewShaders.push('홍채 굴절 비교 · 깊은 평면');
const vertexPositionChunk = '#include <begin_vertex>';
const projectionChunk = '#include <project_vertex>';
const markerVarying = 'varying float studioScreenX; varying vec3 studioRestNormal;\n';
const fragmentOutputChunk = '#include <opaque_fragment>';
const reviewProgramKey = 'studio-surface-review';
const reviewFragmentOutput = `
  if ((studioReviewMode == ${irisMode} || studioReviewMode == ${insetIrisMode}) && !studioClay) {
    outgoingLight = diffuseColor.rgb;
    if (studioIrisEnabled) {
      outgoingLight = studioIris(diffuseColor.rgb, normalize(studioEyeOffset), normalize(studioEyeView));
    }
  } else if (studioReviewMode >= ${guideMode.zebra} && studioReviewMode < ${irisMode}) {
    // 미분 계산은 분할선 양쪽에서 실행해야 경계의 곡률이 깨지지 않는다.
    vec3 guideLight = studioSurfaceGuide(-vViewPosition, nonPerturbedNormal, studioReviewMode);
    if (studioScreenX >= studioDivider) outgoingLight = guideLight;
  } else if (studioClay) {
    float diffuse = max(0.0, dot(normal, normalize(vec3(-0.42, 0.53, 0.73))));
    outgoingLight = vec3(0.12 + 0.67 * diffuse);
  } else if (studioReviewMode == 1) {
    outgoingLight = diffuseColor.rgb;
  } else if (studioReviewMode == 2) {
    float lightLevel = dot(normal, normalize(vec3(-0.5, 0.8, 0.65)));
    float shade = 0.43 + 0.32 * smoothstep(0.05, 0.09, lightLevel)
                       + 0.25 * smoothstep(0.57, 0.61, lightLevel);
    outgoingLight = diffuseColor.rgb * shade;
  } else if (studioReviewMode == 3) {
    outgoingLight = normal * 0.5 + 0.5;
  } else if (studioReviewMode == 4) {
    float edge = smoothstep(0.08, 0.24, abs(normal.z));
    outgoingLight = vec3(edge);
  }
  if (studioEyeMarkers) {
    vec3 rest = normalize(studioRestNormal);
    float dotRadius = length(rest.xy);
    float crossDistance = min(abs(rest.x), abs(rest.y));
    if (rest.z > 0.0 && dotRadius < 0.27 && (dotRadius < 0.065 || crossDistance < 0.018)) {
      outgoingLight = vec3(0.0, 0.92, 1.0);
    }
  }
  #if NUM_CLIPPING_PLANES > 0
    if (!gl_FrontFacing) {
      vec3 innerColor = studioEyeSurface ? vec3(0.03, 0.55, 0.80) : vec3(0.88, 0.21, 0.045);
      outgoingLight = innerColor * (0.45 + 0.55 * abs(normal.z));
    }
  #endif
  ${fragmentOutputChunk}
`;

// 스키닝과 색 공간 변환은 Three.js에 맡기고 복제한 재질의 최종 조명만 바꾼다.
export function attachReviewShaders(sceneModelRoot, weaponNodeObject) {
  const dividerUniform = { value: 0 };
  const insetIrisUniform = { value: false };
  const reviewModeUniform = { value: 0 };
  const guideParameters = Object.fromEntries(
    Object.entries(guideUniforms()).map(([key, value]) => [key, { value }]),
  );
  const characterMeshList = [];
  const weaponMeshSet = new Set();
  weaponNodeObject?.traverse((childSceneNode) => weaponMeshSet.add(childSceneNode));
  function cloneReviewMaterial(originalMeshMaterial, clayUniform, markerUniform, eyeSurface, optics) {
    const reviewMeshMaterial = originalMeshMaterial.clone();
    if (!originalMeshMaterial.isMeshStandardMaterial) return reviewMeshMaterial;
    reviewMeshMaterial.customProgramCacheKey = () => reviewProgramKey;
    reviewMeshMaterial.onBeforeCompile = (compiledShaderProgram) => {
      // 스키닝 전 안구 표면의 법선을 정점에 고정한다. UV와 무관하게 본을 따라간다.
      compiledShaderProgram.uniforms.studioEyeCenter = optics.center;
      compiledShaderProgram.uniforms.studioInsetIris = insetIrisUniform;
      compiledShaderProgram.uniforms.studioIrisEnabled = optics.enabled;
      compiledShaderProgram.uniforms.studioIrisMap = optics.map;
      compiledShaderProgram.uniforms.studioEyeMarkers = markerUniform;
      compiledShaderProgram.uniforms.studioEyeSurface = { value: eyeSurface };
      compiledShaderProgram.vertexShader = irisVaryings + 'uniform vec3 studioEyeCenter;\n' + markerVarying + compiledShaderProgram.vertexShader.replace(
        vertexPositionChunk, vertexPositionChunk + '\n studioRestNormal = normal;'
      ).replace(projectionChunk, projectionChunk + irisVertex + '\n studioScreenX = 0.5 + 0.5 * gl_Position.x / gl_Position.w;');
      compiledShaderProgram.uniforms.studioDivider = dividerUniform;
      Object.assign(compiledShaderProgram.uniforms, guideParameters);
      compiledShaderProgram.uniforms.studioClay = clayUniform;
      compiledShaderProgram.uniforms.studioReviewMode = reviewModeUniform;
      compiledShaderProgram.fragmentShader =
        guideShader + irisVaryings + irisFragment + markerVarying + 'uniform float studioDivider; uniform bool studioEyeMarkers; uniform bool studioEyeSurface; uniform bool studioClay; uniform int studioReviewMode;\n' +
        compiledShaderProgram.fragmentShader.replace(fragmentOutputChunk, reviewFragmentOutput);
    };
    return reviewMeshMaterial;
  }
  sceneModelRoot.traverse((childSceneNode) => {
    if (!childSceneNode.isMesh || weaponMeshSet.has(childSceneNode)) return;
    const markerUniform = { value: false };
    const clayUniform = { value: false };
    const part = portraitPartForName(childSceneNode.userData?.name ?? childSceneNode.name);
    const optics = { enabled: { value: false }, center: { value: new Vector3() }, map: { value: null } };
    characterMeshList.push({ mesh: childSceneNode, part, clayUniform, markerUniform, optics });
    const eyeSurface = portraitParts[part] === portraitParts.eyes;
    const cloneMaterial = (material) => cloneReviewMaterial(material, clayUniform, markerUniform, eyeSurface, optics);
    childSceneNode.material = Array.isArray(childSceneNode.material)
      ? childSceneNode.material.map(cloneMaterial)
      : cloneMaterial(childSceneNode.material);
  });
  const applySection = sectionMaterials(characterMeshList.flatMap(({ mesh }) => mesh.material));
  // 부모 메시를 숨기면 하위 무기도 사라지므로 메시 자체의 카메라 레이어만 전환한다.
  return function updateReviewDisplay({ section, shaderMode = 0, guideValues, dividerPercent = 0, skeletonOnly = false, portraitDisplay = {}, eyeMarkers = false }) {
    applySection(section);
    reviewModeUniform.value = shaderMode;
    insetIrisUniform.value = shaderMode === insetIrisMode;
    dividerUniform.value = surfaceGuides[shaderMode] ? dividerPercent / 100 : 0;
    if (surfaceGuides[shaderMode]) {
      for (const [key, value] of Object.entries(guideUniforms(guideValues))) guideParameters[key].value = value;
    }
    for (const { mesh, part, clayUniform, markerUniform, optics } of characterMeshList) {
      const mode = portraitDisplay[part];
      if ((shaderMode === irisMode || insetIrisUniform.value) && portraitParts[part] === portraitParts.eyes && !optics.attempted && mesh.material.isMeshStandardMaterial) {
        optics.attempted = true;
        bindIris(mesh.material, mesh.geometry, optics);
      }
      markerUniform.value = eyeMarkers && portraitParts[part] === portraitParts.eyes;
      clayUniform.value = mode === portraitModes.clay;
      mesh.layers.set(skeletonOnly || mode === portraitModes.hidden ? 1 : 0);
    }
  };
}
