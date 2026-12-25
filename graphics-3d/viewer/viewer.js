import * as THREE from "three";
import { OrbitControls } from "https://cdn.jsdelivr.net/npm/three@0.180.0/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "https://cdn.jsdelivr.net/npm/three@0.180.0/examples/jsm/loaders/GLTFLoader.js";

const viewport = document.querySelector("#viewport");
const statusElement = document.querySelector("#status");
const fileInput = document.querySelector("#model-file");
const objectSelect = document.querySelector("#object-select");
const detailsElement = document.querySelector("#object-details");
const clearButton = document.querySelector("#clear-selection");
const resetButton = document.querySelector("#reset-button");
const projectionButton = document.querySelector("#projection-button");
const emptyState = document.querySelector("#empty-state");
const sceneSummary = document.querySelector("#scene-summary");

const scene = new THREE.Scene();
scene.background = new THREE.Color("#0c1423");
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
viewport.appendChild(renderer.domElement);

scene.add(new THREE.HemisphereLight(0xdce9ff, 0x38445a, 2.0));
const keyLight = new THREE.DirectionalLight(0xffffff, 2.2);
keyLight.position.set(1, 2, 1);
scene.add(keyLight);

let camera = new THREE.PerspectiveCamera(45, 1, 0.01, 100000);
let controls = new OrbitControls(camera, renderer.domElement);

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let activeRoot = null;
let activeUrl = null;
let entries = [];
let selectedEntry = null;
let sceneMeshCount = 0;
let viewCenter = new THREE.Vector3();
let fitDistance = 10;
let currentView = "isometric";
let perspective = true;
let lastError = "";
let orthoViewHeight = 10;
let pointerStart = null;
let renderScheduled = false;

configureControls();

function configureControls() {
  controls.enableDamping = true;
  controls.dampingFactor = 0.075;
  controls.screenSpacePanning = true;
  controls.minDistance = Math.max(fitDistance * 0.005, 0.001);
  controls.maxDistance = Math.max(fitDistance * 100, controls.minDistance * 100);
  controls.minZoom = 0.01;
  controls.maxZoom = 1000;
  controls.addEventListener("change", requestRender);
}

function requestRender() {
  if (renderScheduled) return;
  renderScheduled = true;
  requestAnimationFrame(renderFrame);
}

function renderFrame() {
  renderScheduled = false;
  const changed = controls.update();
  renderer.render(scene, camera);
  if (changed) requestRender();
}

const formatNumber = (value) => {
  if (!Number.isFinite(Number(value))) return null;
  return Number(value).toLocaleString(undefined, {
    maximumFractionDigits: 2,
  });
};

function setStatus(message, isError = false) {
  statusElement.textContent = message;
  statusElement.dataset.error = String(isError);
  lastError = isError ? message : "";
}

function rawMetadata(mesh) {
  const data = mesh.userData || {};
  if (data.landgenInspection) return data.landgenInspection;
  const kind = data.material_type === "plot_surface"
    ? "plot"
    : data.material_type === "building"
      ? "building"
      : data.material_type === "asphalt"
        ? "road"
        : ["park", "garden", "common_area", "community_area", "shared_area"]
            .includes(data.material_type)
          ? "shared_area"
          : null;
  if (kind === "plot") {
    return {
      ...data,
      kind,
      id: data.plot_id ?? mesh.name,
      area_m2: data.area_m2 ?? data.area,
      height_m: data.height_m ?? data.height,
    };
  }
  if (kind === "building") {
    return {
      ...data,
      kind,
      id: data.building_id ?? mesh.name,
      height_m: data.height_m ?? data.height,
      base_elevation_m: data.base_elevation_m ?? data.base_elevation,
      floor_height_m: data.floor_height_m ?? data.floor_height,
      footprint_dimensions_m:
        data.footprint_dimensions_m ?? data.footprint_dimensions,
    };
  }
  if (kind === "road") {
    return {
      ...data,
      kind,
      ids: data.ids ?? data.road_ids,
      elevation_m: data.elevation_m ?? data.elevation,
      height_m: data.height_m ?? data.height,
    };
  }
  return {
    ...data,
    kind,
    id: data.area_id ?? data.id ?? mesh.name,
    category: data.category ?? data.material_type,
  };
}

function classify(mesh) {
  const metadata = rawMetadata(mesh);
  if (!metadata.kind) return null;
  if (!["plot", "building", "road", "shared_area"].includes(metadata.kind)) {
    return null;
  }
  return metadata;
}

function displayId(entry) {
  const metadata = entry.metadata;
  if (entry.kind === "road") {
    return Array.isArray(metadata.ids) && metadata.ids.length
      ? metadata.ids.join(", ")
      : entry.mesh.name;
  }
  return metadata.id ?? entry.mesh.name;
}

function entryLabel(entry) {
  const labels = {
    plot: "Plot",
    building: "Building",
    road: "Road",
    shared_area: "Shared area",
  };
  return `${labels[entry.kind]} · ${displayId(entry)}`;
}

function releaseRoot(root) {
  if (!root) return;
  const geometries = new Set();
  const materials = new Set();
  const textures = new Set();
  root.traverse((object) => {
    if (object.geometry) geometries.add(object.geometry);
    const objectMaterials = Array.isArray(object.material)
      ? object.material
      : object.material
        ? [object.material]
        : [];
    for (const material of objectMaterials) {
      materials.add(material);
      for (const value of Object.values(material)) {
        if (value && value.isTexture) textures.add(value);
      }
    }
  });
  for (const texture of textures) texture.dispose();
  for (const material of materials) material.dispose();
  for (const geometry of geometries) geometry.dispose();
  scene.remove(root);
}

function restoreHighlight() {
  if (!selectedEntry) return;
  selectedEntry.mesh.material = selectedEntry.originalMaterial;
  selectedEntry = null;
}

function clearSelection() {
  restoreHighlight();
  objectSelect.value = "";
  detailsElement.innerHTML =
    '<p class="placeholder">Select a plot, building, road, or shared area in the model or list.</p>';
  clearButton.disabled = true;
  requestRender();
}

function addDetailRow(list, label, value) {
  if (value === null || value === undefined || value === "") return;
  const dt = document.createElement("dt");
  dt.textContent = label;
  const dd = document.createElement("dd");
  dd.textContent = value;
  list.append(dt, dd);
}

function dimensionsOf(mesh) {
  mesh.updateWorldMatrix(true, false);
  const bounds = new THREE.Box3().setFromObject(mesh);
  const size = bounds.getSize(new THREE.Vector3());
  return {
    x: size.x,
    y: size.y,
    z: size.z,
    bounds,
  };
}

function calculatePlotArea(mesh) {
  const geometry = mesh.geometry;
  const position = geometry.attributes.position;
  const indices = geometry.index?.array;
  const indexCount = indices ? indices.length : position.count;
  mesh.updateWorldMatrix(true, false);
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  const c = new THREE.Vector3();
  let area = 0;
  for (let index = 0; index + 2 < indexCount; index += 3) {
    a.fromBufferAttribute(position, indices ? indices[index] : index)
      .applyMatrix4(mesh.matrixWorld);
    b.fromBufferAttribute(position, indices ? indices[index + 1] : index + 1)
      .applyMatrix4(mesh.matrixWorld);
    c.fromBufferAttribute(position, indices ? indices[index + 2] : index + 2)
      .applyMatrix4(mesh.matrixWorld);
    const cross = b.sub(a).cross(c.sub(a));
    if (cross.y > 0 && cross.y / cross.length() > 0.5) {
      area += cross.y / 2;
    }
  }
  return Number.isFinite(area) && area > 0 ? area : null;
}

function renderDetails(entry) {
  const metadata = entry.metadata;
  const dims = dimensionsOf(entry.mesh);
  const title = document.createElement("h2");
  title.textContent = entryLabel(entry);
  const dl = document.createElement("dl");
  addDetailRow(dl, "Object name", entry.mesh.name || "Unnamed");
  addDetailRow(dl, "Category", entry.kind.replace("_", " "));

  if (entry.kind === "plot") {
    addDetailRow(dl, "Plot ID", metadata.id ?? entry.mesh.name);
    const hasSourceArea =
      metadata.area_m2 != null && Number.isFinite(Number(metadata.area_m2));
    const area = hasSourceArea ? Number(metadata.area_m2) : calculatePlotArea(entry.mesh);
    addDetailRow(
      dl,
      hasSourceArea ? "Area" : "Calculated area",
      area == null ? null : `${formatNumber(area)} m²`,
    );
    addDetailRow(dl, "Height / elevation", metadata.height_m == null
      ? null
      : `${formatNumber(metadata.height_m)} m`);
    addDetailRow(
      dl,
      "Horizontal bounds",
      `${formatNumber(dims.x)} × ${formatNumber(dims.z)} m`,
    );
    if (Array.isArray(metadata.boundary)) {
      addDetailRow(dl, "Boundary vertices", String(metadata.boundary.length));
    }
    const plotId = String(metadata.id ?? entry.mesh.name);
    const buildingIds = entries
      .filter(
        (candidate) =>
          candidate.kind === "building" &&
          String(candidate.metadata.plot_id ?? "") === plotId,
      )
      .map((candidate) => String(candidate.metadata.id ?? candidate.mesh.name));
    addDetailRow(
      dl,
      "Associated buildings",
      buildingIds.length ? buildingIds.join(", ") : "None identified",
    );
  } else if (entry.kind === "building") {
    addDetailRow(dl, "Building ID", metadata.id ?? entry.mesh.name);
    addDetailRow(dl, "Assigned plot", metadata.plot_id);
    addDetailRow(dl, "Building height", metadata.height_m == null
      ? null
      : `${formatNumber(metadata.height_m)} m`);
    addDetailRow(dl, "Base elevation", metadata.base_elevation_m == null
      ? null
      : `${formatNumber(metadata.base_elevation_m)} m`);
    addDetailRow(dl, "Floor count", metadata.floor_count == null
      ? "Not present in GLB"
      : String(metadata.floor_count));
    addDetailRow(dl, "Floor height", metadata.floor_height_m == null
      ? "Not present in GLB"
      : `${formatNumber(metadata.floor_height_m)} m`);
    addDetailRow(dl, "Roof type", metadata.roof_type);
    const footprint = metadata.footprint_dimensions_m;
    addDetailRow(
      dl,
      "Footprint dimensions",
      Array.isArray(footprint)
        ? `${formatNumber(footprint[0])} × ${formatNumber(footprint[1])} m`
        : `${formatNumber(dims.x)} × ${formatNumber(dims.z)} m (bounds)`,
    );
  } else if (entry.kind === "road") {
    addDetailRow(dl, "Road IDs", displayId(entry));
    addDetailRow(dl, "Elevation", metadata.elevation_m == null
      ? null
      : `${formatNumber(metadata.elevation_m)} m`);
    addDetailRow(dl, "Vertical thickness", metadata.height_m == null
      ? null
      : `${formatNumber(metadata.height_m)} m`);
    addDetailRow(
      dl,
      "Bounding dimensions",
      `${formatNumber(dims.x)} × ${formatNumber(dims.y)} × ${formatNumber(dims.z)} m`,
    );
  } else {
    addDetailRow(dl, "Area ID", metadata.id ?? entry.mesh.name);
    addDetailRow(dl, "Area category", metadata.category);
    addDetailRow(
      dl,
      "Bounding dimensions",
      `${formatNumber(dims.x)} × ${formatNumber(dims.y)} × ${formatNumber(dims.z)} m`,
    );
  }

  detailsElement.replaceChildren(title, dl);
}

function selectEntry(entry) {
  restoreHighlight();
  if (!entry) {
    clearSelection();
    return;
  }
  selectedEntry = entry;
  const sourceMaterials = Array.isArray(entry.originalMaterial)
    ? entry.originalMaterial
    : [entry.originalMaterial];
  const highlighted = sourceMaterials.map((material) => {
    const clone = material.clone();
    if (clone.emissive) {
      clone.emissive.set("#fbbf24");
      clone.emissiveIntensity = 0.7;
    } else if (clone.color) {
      clone.color.lerp(new THREE.Color("#fbbf24"), 0.45);
    }
    return clone;
  });
  entry.mesh.material = Array.isArray(entry.originalMaterial)
    ? highlighted
    : highlighted[0];
  objectSelect.value = entry.key;
  clearButton.disabled = false;
  renderDetails(entry);
  requestRender();
}

function buildEntryList(root) {
  entries = [];
  sceneMeshCount = 0;
  const roofTypes = new Map();
  root.traverse((object) => {
    if (object.isMesh) sceneMeshCount += 1;
    const metadata = object.userData || {};
    if (metadata.material_type === "building_roof" && metadata.building_id) {
      roofTypes.set(String(metadata.building_id), metadata.roof_type);
    }
  });
  root.traverse((object) => {
    if (!object.isMesh) return;
    let metadata = classify(object);
    if (!metadata) return;
    if (metadata.kind === "building" && !metadata.roof_type) {
      metadata = {
        ...metadata,
        roof_type: roofTypes.get(String(metadata.id ?? object.name)),
      };
    }
    entries.push({
      key: object.uuid,
      kind: metadata.kind,
      metadata,
      mesh: object,
      originalMaterial: object.material,
    });
  });
  entries.sort((a, b) =>
    entryLabel(a).localeCompare(entryLabel(b), undefined, {
      numeric: true,
      sensitivity: "base",
    }),
  );
  objectSelect.replaceChildren(new Option("Select an object…", ""));
  for (const entry of entries) {
    objectSelect.add(new Option(entryLabel(entry), entry.key));
  }
  objectSelect.disabled = entries.length === 0;
  clearButton.disabled = true;
}

function viewDirection(view) {
  const directions = {
    top: new THREE.Vector3(0, 1, 0),
    front: new THREE.Vector3(0, 0, 1),
    side: new THREE.Vector3(1, 0, 0),
    isometric: new THREE.Vector3(1, 0.8, 1),
  };
  return directions[view] || directions.isometric;
}

function setView(view) {
  if (!activeRoot) return;
  currentView = view;
  const direction = viewDirection(view).normalize();
  camera.up.set(0, 1, 0);
  if (view === "top") camera.up.set(0, 0, -1);
  camera.position.copy(viewCenter).addScaledVector(direction, fitDistance);
  camera.lookAt(viewCenter);
  if (camera.isOrthographicCamera) {
    camera.zoom = 1;
    camera.updateProjectionMatrix();
  }
  controls.dispose();
  controls = new OrbitControls(camera, renderer.domElement);
  configureControls();
  controls.target.copy(viewCenter);
  controls.update();
  requestRender();
}

function resetView() {
  if (!activeRoot) return;
  setView("isometric");
}

function cameraClipPlanes() {
  const near = Math.max(fitDistance / 1000, 0.001);
  return { near, far: fitDistance * 110 };
}

function replaceCamera(nextPerspective) {
  if (!activeRoot) return;
  const oldPosition = camera.position.clone();
  const oldUp = camera.up.clone();
  const target = controls.target.clone();
  const distance = oldPosition.distanceTo(target);
  const { near, far } = cameraClipPlanes();
  controls.dispose();
  perspective = nextPerspective;
  if (perspective) {
    camera = new THREE.PerspectiveCamera(
      45,
      viewport.clientWidth / Math.max(1, viewport.clientHeight),
      near,
      far,
    );
  } else {
    const height =
      2 * fitDistance * Math.tan(THREE.MathUtils.degToRad(45) / 2);
    orthoViewHeight = height;
    const aspect = viewport.clientWidth / Math.max(1, viewport.clientHeight);
    camera = new THREE.OrthographicCamera(
      (-height * aspect) / 2,
      (height * aspect) / 2,
      height / 2,
      -height / 2,
      near,
      far,
    );
    camera.zoom = fitDistance / Math.max(distance, 0.0001);
    camera.updateProjectionMatrix();
  }
  camera.position.copy(oldPosition);
  camera.up.copy(oldUp);
  camera.lookAt(target);
  controls = new OrbitControls(camera, renderer.domElement);
  configureControls();
  controls.target.copy(target);
  controls.update();
  projectionButton.textContent = perspective ? "Perspective" : "Orthographic";
  requestRender();
}

function zoomBy(zoomIn) {
  const factor = zoomIn ? 1 / 1.2 : 1.2;
  if (camera.isOrthographicCamera) {
    camera.zoom = THREE.MathUtils.clamp(
      camera.zoom / factor,
      0.01,
      1000,
    );
    camera.updateProjectionMatrix();
  } else {
    const offset = camera.position.clone().sub(controls.target);
    const distance = THREE.MathUtils.clamp(
      offset.length() * factor,
      controls.minDistance,
      controls.maxDistance,
    );
    camera.position.copy(controls.target).add(offset.setLength(distance));
  }
  controls.update();
  requestRender();
}

function enableControls(enabled) {
  document.querySelectorAll("[data-view], #zoom-in, #zoom-out").forEach(
    (button) => {
      button.disabled = !enabled;
    },
  );
  resetButton.disabled = !enabled;
  projectionButton.disabled = !enabled;
}

function fitModel(root) {
  root.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(root);
  if (bounds.isEmpty()) throw new Error("GLB contains no visible geometry.");
  const size = bounds.getSize(new THREE.Vector3());
  const maxDimension = Math.max(size.x, size.y, size.z);
  if (!Number.isFinite(maxDimension) || maxDimension <= 0) {
    throw new Error("GLB has invalid or zero-sized bounds.");
  }
  viewCenter.copy(bounds.getCenter(new THREE.Vector3()));
  fitDistance = (maxDimension / 2 / Math.tan(THREE.MathUtils.degToRad(45) / 2)) * 1.55;
  const aspect = viewport.clientWidth / Math.max(1, viewport.clientHeight);
  const { near, far } = cameraClipPlanes();
  camera = new THREE.PerspectiveCamera(
    45,
    aspect,
    near,
    far,
  );
  controls.dispose();
  controls = new OrbitControls(camera, renderer.domElement);
  configureControls();
  controls.target.copy(viewCenter);
  perspective = true;
  projectionButton.textContent = "Perspective";
  setView("isometric");
}

function resize() {
  const width = Math.max(1, viewport.clientWidth);
  const height = Math.max(1, viewport.clientHeight);
  renderer.setSize(width, height, false);
  if (perspective) {
    camera.aspect = width / height;
  } else {
    camera.left = (-orthoViewHeight * width / height) / 2;
    camera.right = (orthoViewHeight * width / height) / 2;
    camera.top = orthoViewHeight / 2;
    camera.bottom = -orthoViewHeight / 2;
  }
  camera.updateProjectionMatrix();
}

async function loadArrayBuffer(buffer, label) {
  setStatus(`Loading ${label}…`);
  try {
    const gltf = await new Promise((resolve, reject) => {
      new GLTFLoader().parse(buffer, "", resolve, reject);
    });
    const nextRoot = gltf.scene;
    if (!nextRoot || !nextRoot.children.length) {
      throw new Error("GLB does not contain a scene.");
    }
    nextRoot.updateMatrixWorld(true);
    const nextBounds = new THREE.Box3().setFromObject(nextRoot);
    const nextSize = nextBounds.getSize(new THREE.Vector3());
    if (
      nextBounds.isEmpty() ||
      ![nextSize.x, nextSize.y, nextSize.z].every(Number.isFinite) ||
      Math.max(nextSize.x, nextSize.y, nextSize.z) <= 0
    ) {
      throw new Error("GLB contains no visible geometry or has invalid bounds.");
    }
    restoreHighlight();
    releaseRoot(activeRoot);
    entries = [];
    activeRoot = nextRoot;
    scene.add(activeRoot);
    fitModel(activeRoot);
    buildEntryList(activeRoot);
    emptyState.hidden = true;
    enableControls(true);
    sceneSummary.textContent =
      `${entries.length} selectable object${entries.length === 1 ? "" : "s"}`;
    setStatus(`Loaded ${label}`);
    requestRender();
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    setStatus(`Unable to load ${label}: ${message}`, true);
  }
}

async function loadUrl(url) {
  try {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} ${response.statusText}`);
    }
    await loadArrayBuffer(await response.arrayBuffer(), url);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    setStatus(`Unable to load ${url}: ${message}`, true);
  }
}

function loadFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".glb")) {
    setStatus("Choose a binary .glb file; external .gltf assets are not supported.", true);
    return;
  }
  if (activeUrl) URL.revokeObjectURL(activeUrl);
  activeUrl = URL.createObjectURL(file);
  file.arrayBuffer()
    .then((buffer) => loadArrayBuffer(buffer, file.name))
    .catch((error) => {
      const message = error instanceof Error ? error.message : String(error);
      setStatus(`Unable to read ${file.name}: ${message}`, true);
    });
}

function pickObject(event) {
  if (!activeRoot) return;
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(
    entries.map((entry) => entry.mesh),
    false,
  );
  if (!hits.length) {
    clearSelection();
    return;
  }
  const entry = entries.find((candidate) => candidate.mesh === hits[0].object);
  selectEntry(entry || null);
}

function projectObject(name) {
  const entry = entries.find((candidate) => candidate.mesh.name === name);
  if (!entry) return null;
  const bounds = new THREE.Box3().setFromObject(entry.mesh);
  const point = bounds.getCenter(new THREE.Vector3()).project(camera);
  return {
    x: ((point.x + 1) / 2) * renderer.domElement.clientWidth,
    y: ((1 - point.y) / 2) * renderer.domElement.clientHeight,
  };
}

fileInput.addEventListener("change", (event) => loadFile(event.target.files[0]));
objectSelect.addEventListener("change", () => {
  selectEntry(entries.find((entry) => entry.key === objectSelect.value) || null);
});
clearButton.addEventListener("click", clearSelection);
resetButton.addEventListener("click", resetView);
projectionButton.addEventListener("click", () => replaceCamera(!perspective));
document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => setView(button.dataset.view));
});
document.querySelector("#zoom-in").addEventListener("click", () => zoomBy(true));
document.querySelector("#zoom-out").addEventListener("click", () => zoomBy(false));
renderer.domElement.addEventListener("pointerup", (event) => {
  if (
    event.button === 0 &&
    pointerStart &&
    Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y) < 5
  ) {
    pickObject(event);
  }
  pointerStart = null;
});
renderer.domElement.addEventListener("pointerdown", (event) => {
  pointerStart = event.button === 0
    ? { x: event.clientX, y: event.clientY }
    : null;
});
viewport.addEventListener("dragover", (event) => event.preventDefault());
viewport.addEventListener("drop", (event) => {
  event.preventDefault();
  loadFile(event.dataTransfer.files[0]);
});
window.addEventListener("resize", resize);
window.addEventListener("keydown", (event) => {
  if (event.target instanceof HTMLInputElement ||
      event.target instanceof HTMLSelectElement) return;
  const key = event.key.toLowerCase();
  if (key === "escape") clearSelection();
  else if (key === "r") resetView();
  else if (key === "t") setView("top");
  else if (key === "f") setView("front");
  else if (key === "s") setView("side");
  else if (key === "i") setView("isometric");
  else if (key === "p" && activeRoot) replaceCamera(!perspective);
});

window.landgenViewer = {
  getState: () => {
    return {
      loaded: Boolean(activeRoot),
      meshCount: sceneMeshCount,
      entryCount: entries.length,
      objectNames: entries.map((entry) => entry.mesh.name),
      objects: entries.map((entry) => ({
        name: entry.mesh.name,
        kind: entry.kind,
        metadata: entry.metadata,
      })),
      selectedName: selectedEntry?.mesh.name || null,
      view: currentView,
      perspective,
      cameraNear: camera.near,
      cameraFar: camera.far,
      cameraPosition: camera.position.toArray(),
      cameraTarget: controls.target.toArray(),
      error: lastError,
    };
  },
  selectObject: (name) =>
    selectEntry(entries.find((entry) => entry.mesh.name === name) || null),
  materialIsOriginal: (name) => {
    const entry = entries.find((candidate) => candidate.mesh.name === name);
    return Boolean(entry && entry.mesh.material === entry.originalMaterial);
  },
  projectObject,
  clearSelection,
  setView,
  resetView,
  zoomIn: () => zoomBy(true),
  zoomOut: () => zoomBy(false),
  loadUrl,
};

resize();
requestRender();
const modelUrl = new URLSearchParams(window.location.search).get("model");
if (modelUrl) loadUrl(new URL(modelUrl, window.location.href).href);
