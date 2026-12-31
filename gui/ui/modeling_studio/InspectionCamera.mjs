// 정면에서 화면 오른쪽이 +X다. 원화별 실측 카메라 정합과 독립적인 검수용 각도다.
const bearings = ['정면', '우전방', '우측', '우후방', '후면', '좌후방', '좌측', '좌전방'];
const elevations = [0, 30, 60, -30, -60, 90, -90];
const radians = Math.PI / 180;
const poleOffset = 1e-5;

export const inspectionViews = elevations.map((pitch) => {
  const pole = Math.abs(pitch) === 90;
  const label = pole ? (pitch > 0 ? '바로 위' : '바로 아래')
    : pitch === 0 ? '수평' : (pitch > 0 ? '위' : '아래') + ' ' + Math.abs(pitch) + '°';
  const angle = pitch * radians;
  const radius = Math.cos(angle);
  const directions = (pole ? [label] : bearings).map((name, index) => {
    const yaw = index * 45;
    const axis = pole
      ? [0, Math.sign(pitch), poleOffset]
      : [radius * Math.sin(yaw * radians), Math.sin(angle), radius * Math.cos(yaw * radians)];
    return { name: pole ? name : name + ' ' + yaw + '°', axis };
  });
  return { label, directions };
});

export function rotateInspectionCamera(session, axis) {
  if (!session || !axis) return;
  const [, target, zoom] = session.readStudioCamera();
  session.setStudioCamera(axis, target, zoom);
}
