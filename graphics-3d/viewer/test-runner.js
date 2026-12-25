const result = document.querySelector("#result");
const frame = document.querySelector("#viewer");
const params = new URLSearchParams(window.location.search);
const model = params.get("model");

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function sameVector(left, right) {
  return left.length === right.length &&
    left.every((value, index) => Math.abs(value - right[index]) < 1e-5);
}

async function dragControls(frame, button, start, end) {
  const canvas = frame.contentDocument.querySelector("canvas");
  assert(canvas, "viewer canvas is available for camera interaction tests");
  canvas.setPointerCapture = () => {};
  canvas.releasePointerCapture = () => {};
  const rect = canvas.getBoundingClientRect();
  const coordinates = (point) => ({
    x: rect.left + rect.width * point[0],
    y: rect.top + rect.height * point[1],
  });
  const send = (type, point, buttons) => {
    const position = coordinates(point);
    canvas.dispatchEvent(new PointerEvent(type, {
      bubbles: true,
      button,
      buttons,
      clientX: position.x,
      clientY: position.y,
      isPrimary: true,
      pointerId: 17,
      pointerType: "mouse",
    }));
  };

  send("pointerdown", start, button === 0 ? 1 : 2);
  for (let step = 1; step <= 4; step += 1) {
    const amount = step / 4;
    send("pointermove", [
      start[0] + (end[0] - start[0]) * amount,
      start[1] + (end[1] - start[1]) * amount,
    ], button === 0 ? 1 : 2);
  }
  send("pointerup", end, 0);
  await new Promise((resolve) => setTimeout(resolve, 100));
}

async function waitForViewer() {
  const started = Date.now();
  while (Date.now() - started < 20000) {
    const viewer = frame.contentWindow?.landgenViewer;
    if (viewer?.getState().loaded) return viewer;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error("Viewer did not load the supplied GLB within 20 seconds.");
}

async function run() {
  if (!model) throw new Error("Pass a representative GLB with ?model=...");
  frame.src = `./index.html?model=${encodeURIComponent(model)}&viewerVersion=3`;
  const viewer = await waitForViewer();
  const checks = [];
  const check = (condition, message) => {
    assert(condition, message);
    checks.push(`PASS ${message}`);
  };

  const initial = viewer.getState();
  check(initial.loaded && initial.meshCount > 0, "loads a GLB scene");
  check(
    Number.isFinite(initial.cameraFar / initial.cameraNear) &&
      initial.cameraFar / initial.cameraNear <= 110000.001,
    "uses a depth range suitable for metre-scale geometry",
  );
  check(initial.view === "isometric", "initially frames the model isometrically");

  const beforeZoom = viewer.getState().cameraPosition;
  frame.contentDocument.querySelector("#zoom-in").click();
  const afterZoom = viewer.getState().cameraPosition;
  check(!sameVector(beforeZoom, afterZoom), "zoom control changes camera distance");
  frame.contentDocument.querySelector("#reset-button").click();
  check(
    sameVector(viewer.getState().cameraPosition, beforeZoom),
    "reset restores the initial camera",
  );
  frame.contentDocument.querySelector("#zoom-out").click();
  check(
    !sameVector(viewer.getState().cameraPosition, beforeZoom),
    "zoom out changes camera distance",
  );
  frame.contentDocument.querySelector("#reset-button").click();

  for (const view of ["top", "front", "side", "isometric"]) {
    frame.contentDocument.querySelector(`[data-view="${view}"]`).click();
    check(viewer.getState().view === view, `switches to ${view} view`);
  }
  frame.contentDocument.dispatchEvent(
    new KeyboardEvent("keydown", { key: "t", bubbles: true }),
  );
  check(viewer.getState().view === "top", "supports keyboard view shortcuts");
  viewer.setView("isometric");
  const perspective = viewer.getState().perspective;
  frame.contentDocument.querySelector("#projection-button").click();
  check(
    viewer.getState().perspective !== perspective,
    "toggles perspective and orthographic projection",
  );
  viewer.setView("isometric");
  frame.contentDocument.querySelector("#reset-button").click();
  const interactionStart = viewer.getState();
  await dragControls(frame, 0, [0.35, 0.4], [0.62, 0.55]);
  check(
    !sameVector(viewer.getState().cameraPosition, interactionStart.cameraPosition),
    "rotates the camera with left-drag",
  );
  frame.contentDocument.querySelector("#reset-button").click();
  await dragControls(frame, 2, [0.35, 0.4], [0.62, 0.55]);
  check(
    !sameVector(viewer.getState().cameraTarget, interactionStart.cameraTarget),
    "pans the camera with right-drag",
  );
  frame.contentDocument.querySelector("#reset-button").click();
  check(
    sameVector(viewer.getState().cameraPosition, interactionStart.cameraPosition) &&
      sameVector(viewer.getState().cameraTarget, interactionStart.cameraTarget),
    "reset restores camera after rotation and pan",
  );

  const plot = initial.objects.find((object) => object.kind === "plot");
  if (plot) {
    const select = frame.contentDocument.querySelector("#object-select");
    const option = [...select.options].find((item) =>
      item.textContent.includes(plot.name),
    );
    select.value = option.value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    check(
      viewer.getState().selectedName === plot.name,
      "selects and highlights a plot",
    );
    check(
      !viewer.materialIsOriginal(plot.name),
      "highlights with a temporary material copy",
    );
    const plotText = frame.contentDocument.querySelector("#object-details").textContent;
    check(plotText.includes(String(plot.metadata.id)), "shows selected plot metadata");
    check(
      plotText.toLowerCase().includes("area"),
      "shows source or calculated plot area",
    );
    frame.contentDocument.querySelector("#clear-selection").click();
    check(
      viewer.getState().selectedName === null &&
        viewer.materialIsOriginal(plot.name),
      "clears plot selection and restores its material",
    );
  }

  const building = initial.objects.find((object) => object.kind === "building");
  if (building) {
    viewer.selectObject(building.name);
    const buildingText =
      frame.contentDocument.querySelector("#object-details").textContent;
    check(
      buildingText.includes(String(building.metadata.id)),
      "shows selected building metadata",
    );
    if (building.metadata.roof_type != null) {
      check(buildingText.includes("Roof type"), "shows available roof type");
    }
    if (building.metadata.floor_count != null) {
      check(
        buildingText.includes(String(building.metadata.floor_count)),
        "shows available building floor count",
      );
    }
    if (building.metadata.height_m != null) {
      check(buildingText.includes("Building height"), "shows building height");
    }
    if (building.metadata.floor_height_m != null) {
      check(buildingText.includes("Floor height"), "shows floor height");
    }
    viewer.clearSelection();
  }

  for (const kind of ["road", "shared_area"]) {
    const entry = initial.objects.find((object) => object.kind === kind);
    if (!entry) continue;
    viewer.selectObject(entry.name);
    check(
      viewer.getState().selectedName === entry.name,
      `selects and identifies ${kind.replace("_", " ")}`,
    );
    viewer.clearSelection();
  }

  const expectedEntryCount = initial.entryCount;
  await viewer.loadUrl(new URL(model, window.location.href).href);
  check(
    viewer.getState().loaded &&
      viewer.getState().entryCount === expectedEntryCount &&
      viewer.getState().selectedName === null,
    "replaces a loaded GLB and clears stale selection",
  );
  const alternate = params.get("alternate");
  if (alternate) {
    await viewer.loadUrl(new URL(alternate, window.location.href).href);
    check(
      viewer.getState().loaded && viewer.getState().meshCount > 0,
      "loads a different valid GLB",
    );
    await viewer.loadUrl(new URL(model, window.location.href).href);
  }
  await viewer.loadUrl(new URL("./missing-viewer-test.glb", window.location.href).href);
  check(
    viewer.getState().error.includes("Unable to load"),
    "reports a missing or invalid GLB without crashing",
  );

  result.className = "pass";
  result.textContent = `${checks.length} browser checks passed:\n${checks.join("\n")}`;
}

run().catch((error) => {
  result.className = "fail";
  result.textContent = `FAIL ${error instanceof Error ? error.message : String(error)}`;
});
