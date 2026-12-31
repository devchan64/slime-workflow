import { portraitPartForName, portraitModes } from './PortraitReview.mjs';
export const studioReviewShaders = ['기존 조명', '기본색', '툰 음영', '법선', '윤곽'];
const fragmentOutputChunk = '#include <opaque_fragment>';
const reviewProgramKey = 'studio-surface-review';
const reviewFragmentOutput = `
  if (studioClay) {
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
  ${fragmentOutputChunk}
`;

// 스키닝과 색 공간 변환은 Three.js에 맡기고 복제한 재질의 최종 조명만 바꾼다.
export function attachReviewShaders(sceneModelRoot, weaponNodeObject) {
  const reviewModeUniform = { value: 0 };
  const characterMeshList = [];
  const weaponMeshSet = new Set();
  weaponNodeObject?.traverse((childSceneNode) => weaponMeshSet.add(childSceneNode));
  function cloneReviewMaterial(originalMeshMaterial, clayUniform) {
    if (!originalMeshMaterial.isMeshStandardMaterial) return originalMeshMaterial;
    const reviewMeshMaterial = originalMeshMaterial.clone();
    reviewMeshMaterial.customProgramCacheKey = () => reviewProgramKey;
    reviewMeshMaterial.onBeforeCompile = (compiledShaderProgram) => {
      compiledShaderProgram.uniforms.studioClay = clayUniform;
      compiledShaderProgram.uniforms.studioReviewMode = reviewModeUniform;
      compiledShaderProgram.fragmentShader =
        'uniform bool studioClay; uniform int studioReviewMode;\n' +
        compiledShaderProgram.fragmentShader.replace(fragmentOutputChunk, reviewFragmentOutput);
    };
    return reviewMeshMaterial;
  }
  sceneModelRoot.traverse((childSceneNode) => {
    if (!childSceneNode.isMesh || weaponMeshSet.has(childSceneNode)) return;
    const clayUniform = { value: false };
    const part = portraitPartForName(childSceneNode.userData?.name ?? childSceneNode.name);
    characterMeshList.push({ mesh: childSceneNode, part, clayUniform });
    const cloneMaterial = (material) => cloneReviewMaterial(material, clayUniform);
    childSceneNode.material = Array.isArray(childSceneNode.material)
      ? childSceneNode.material.map(cloneMaterial)
      : cloneMaterial(childSceneNode.material);
  });
  // 부모 메시를 숨기면 하위 무기도 사라지므로 메시 자체의 카메라 레이어만 전환한다.
  return function updateReviewDisplay({ shaderMode = 0, skeletonOnly = false, portraitDisplay = {} }) {
    reviewModeUniform.value = shaderMode;
    for (const { mesh, part, clayUniform } of characterMeshList) {
      const mode = portraitDisplay[part];
      clayUniform.value = mode === portraitModes.clay;
      mesh.layers.set(skeletonOnly || mode === portraitModes.hidden ? 1 : 0);
    }
  };
}
