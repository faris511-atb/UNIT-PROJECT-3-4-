/*
 * Makes the cashier model ready for the web (main/static/main/models/cashier.glb).
 * The source is the PBR export of the character (base_basic_pbr.glb: one skinned mesh, a 52-bone humanoid rig,
 * base colour + normal + metallic/roughness maps). Its look is kept: the geometry, UVs, rig, materials and
 * textures are not redesigned. What changes:
 *   - the arm skinning of the auto-rig is repaired (cashier_rig_repair.mjs): in the export the hands and forearms
 *     are joined to the hips and the arm weights spread over the shirt and the trousers, so lifting an arm pulled the
 *     body with it. Arms and body are separated below the armpits (the openings get small caps in the colour
 *     around them) and each part follows only its own bones;
 *   - the skin keeps the 4 strongest bone weights of each vertex (what WebGL / three.js read);
 *   - the textures stay 2048 x 2048 and are stored as WebP;
 *   - the geometry is quantized and compressed (EXT_meshopt_compression).
 *
 *   npm install @gltf-transform/core@4 @gltf-transform/functions@4 @gltf-transform/extensions@4 sharp meshoptimizer
 *   node tools/optimize_cashier.mjs base_basic_pbr.glb main/static/main/models/cashier.glb
 */
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { prune, dedup, textureCompress, meshopt } from "@gltf-transform/functions";
import { MeshoptEncoder, MeshoptDecoder } from "meshoptimizer";
import sharp from "sharp";
import { repairArms } from "./cashier_rig_repair.mjs";

await MeshoptEncoder.ready; await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ "meshopt.encoder": MeshoptEncoder, "meshopt.decoder": MeshoptDecoder });
const doc = await io.read(process.argv[2]);

// the base colour texture, read once: the caps take the colour of the surface around them
const baseTex = doc.getRoot().listMaterials()[0].getBaseColorTexture();
const raw = await sharp(Buffer.from(baseTex.getImage())).removeAlpha().raw().toBuffer({ resolveWithObject: true });
repairArms(doc, { baseColor: { data: raw.data, width: raw.info.width, height: raw.info.height, channels: raw.info.channels } });

await doc.transform(
  prune(), dedup(),
  textureCompress({ encoder: sharp, targetFormat: "webp", quality: 90 }),
  prune(),
  meshopt({ encoder: MeshoptEncoder, level: "medium" }),
);
await io.write(process.argv[3], doc);
