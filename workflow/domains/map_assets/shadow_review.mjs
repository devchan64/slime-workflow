import { readFileSync } from 'node:fs';
import * as renderer from '../../../gui/ui/map/vendor/field-renderer/field-renderer.mjs';
import { contactProfile, inspectContacts, proposeContactFit } from '../../../gui/billboardContact.mjs';

import { reviewPlacements } from '../../../gui/billboardTerrain.mjs';

const inputs = JSON.parse(readFileSync(0, 'utf8'));
const results = inputs.map(({ properties, textureKey, width, height, alpha, surfaces, settings = {} }) => {
  const pixels = alpha && Buffer.from(alpha, 'base64');
  const profile = pixels ? contactProfile(pixels, width, height)
    : { width, height, points: [], left: 0, right: width };
  profile.textureKey = textureKey;
  profile.alpha = pixels;
  const { model, ...metrics } = inspectContacts(renderer, properties, profile, settings);
  if (!alpha) return model;
  const proposal = proposeContactFit(renderer, properties, profile, settings);
  const { layers, ...bounds } = model;
  const placementReview = surfaces && reviewPlacements(renderer, properties, profile, settings.points, surfaces);
  return { ...bounds, ...metrics, proposal, placementReview };
});
process.stdout.write(JSON.stringify(results));
