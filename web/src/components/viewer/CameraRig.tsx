// Cameras and orbit controls: perspective or orthographic, presets, fit and focus with smooth 400 ms tweens.
import { OrbitControls } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import type { Box, Vec3 } from '../../types'
import { box3 } from './geometry'
import type { CamRequest, ViewPreset } from './model'

const FOV = 40
const TWEEN_MS = 400
/** From the target toward the camera for the close clash view: 3/4, a little lower than the 3D preset. */
const CLASH_DIR = new THREE.Vector3(0.95, 0.62, 1.3).normalize()

/** Unit vectors from the target to the camera, in world space (y up, +z south, +x east). */
const PRESET_DIR: Record<ViewPreset, THREE.Vector3> = {
  '3d': new THREE.Vector3(0.95, 0.78, 1.3).normalize(),
  top: new THREE.Vector3(0, 1, 0.002).normalize(),
  front: new THREE.Vector3(0, 0, 1),
  side: new THREE.Vector3(1, 0, 0),
}

interface Pose {
  target: THREE.Vector3
  dir: THREE.Vector3
  dist: number
  zoom: number
}

interface Tween {
  t0: number
  from: Pose
  to: Pose
}

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)

/** Grow a box to at least `min` metres on every axis, around its centre. */
function atLeast(b: THREE.Box3, min: number): THREE.Box3 {
  const c = b.getCenter(new THREE.Vector3())
  const s = b.getSize(new THREE.Vector3()).max(new THREE.Vector3(min, min, min))
  return new THREE.Box3().setFromCenterAndSize(c, s)
}

/** The camera pose that frames `box` looking along -dir, for the given camera and canvas size. */
function fitPose(box: THREE.Box3, dir: THREE.Vector3, ortho: boolean, w: number, h: number, padding: number): Pose {
  const target = box.getCenter(new THREE.Vector3())
  const back = dir.clone().normalize()
  const fwd = back.clone().negate()
  const worldUp = Math.abs(back.y) > 0.999 ? new THREE.Vector3(0, 0, -1) : new THREE.Vector3(0, 1, 0)
  const right = new THREE.Vector3().crossVectors(fwd, worldUp).normalize()
  const up = new THREE.Vector3().crossVectors(right, fwd).normalize()
  const aspect = Math.max(w, 1) / Math.max(h, 1)
  const tanV = Math.tan(THREE.MathUtils.degToRad(FOV / 2))
  const tanH = tanV * aspect
  let need = 0
  let maxX = 0
  let maxY = 0
  let maxZ = 0
  const p = new THREE.Vector3()
  for (let i = 0; i < 8; i++) {
    p.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(target)
    const x = Math.abs(p.dot(right)) * padding
    const y = Math.abs(p.dot(up)) * padding
    const z = p.dot(back)
    maxX = Math.max(maxX, x)
    maxY = Math.max(maxY, y)
    maxZ = Math.max(maxZ, z)
    need = Math.max(need, z + x / tanH, z + y / tanV)
  }
  if (!ortho) return { target, dir: back, dist: Math.max(need, 0.8), zoom: 1 }
  const zoom = Math.min(Math.max(w, 1) / Math.max(2 * maxX, 0.05), Math.max(h, 1) / Math.max(2 * maxY, 0.05))
  return { target, dir: back, dist: Math.max(maxZ * 2 + 5, 30), zoom }
}

function currentPose(cam: THREE.Camera, target: THREE.Vector3): Pose {
  const d = cam.position.clone().sub(target)
  const dist = d.length() || 1
  return {
    target: target.clone(),
    dir: d.divideScalar(dist),
    dist,
    zoom: (cam as THREE.OrthographicCamera).isOrthographicCamera ? (cam as THREE.OrthographicCamera).zoom : 1,
  }
}

function matchPreset(dir: THREE.Vector3): ViewPreset | null {
  for (const k of Object.keys(PRESET_DIR) as ViewPreset[]) if (dir.dot(PRESET_DIR[k]) > 0.9995) return k
  return null
}

export interface CameraRigProps {
  /** Re-frame (without a tween) when this changes: the scene id. */
  frameKey: string
  centre: Vec3
  /** Everything (mm). */
  bounds: Box
  /** The clash zone or selected element (mm), framed by key F. */
  focusBox: Box | null
  elementBox: (id: string) => Box | null
  request: CamRequest | null
  ortho: boolean
  autoRotate: boolean
  onView: (v: ViewPreset | null) => void
}

export default function CameraRig(p: CameraRigProps) {
  const set = useThree((s) => s.set)
  const get = useThree((s) => s.get)
  const [persp] = useState(() => {
    const c = new THREE.PerspectiveCamera(FOV, 1, 0.02, 800)
    c.position.set(8, 6, 10)
    return c
  })
  const [orthoCam] = useState(() => {
    const c = new THREE.OrthographicCamera(-1, 1, 1, -1, -800, 1600)
    c.position.set(8, 6, 10)
    return c
  })
  const camera = p.ortho ? orthoCam : persp
  const controls = useRef<OrbitControlsImpl>(null)
  const target = useRef(new THREE.Vector3())
  const tween = useRef<Tween | null>(null)
  const pending = useRef(true)
  /** A command that arrived before the first framing of a scene; it runs right after that framing. */
  const deferred = useRef<CamRequest | null>(null)
  const lastView = useRef<ViewPreset | null | undefined>(undefined)
  const latest = useRef(p)
  latest.current = p

  // Switch between perspective and orthographic, keeping what the user sees.
  useLayoutEffect(() => {
    const prev = get().camera
    const { width: w, height: h } = get().size
    if (prev !== camera) {
      // Finish a running tween first, so a preset chosen just before the switch still lands.
      const tw = tween.current
      if (tw) {
        prev.position.copy(tw.to.target).addScaledVector(tw.to.dir, tw.to.dist)
        if (prev === orthoCam) orthoCam.zoom = tw.to.zoom
        target.current.copy(tw.to.target)
      }
      const pose = currentPose(prev, target.current)
      const tanV = Math.tan(THREE.MathUtils.degToRad(FOV / 2))
      if ((camera as THREE.OrthographicCamera).isOrthographicCamera) {
        const visibleH = 2 * pose.dist * tanV
        orthoCam.zoom = Math.max(h, 1) / Math.max(visibleH, 0.01)
        orthoCam.position.copy(pose.target).addScaledVector(pose.dir, Math.max(pose.dist, 30))
      } else {
        const d = prev === orthoCam ? Math.max(h, 1) / (2 * orthoCam.zoom * tanV) : pose.dist
        persp.position.copy(pose.target).addScaledVector(pose.dir, d)
      }
    }
    persp.aspect = Math.max(w, 1) / Math.max(h, 1)
    orthoCam.left = -w / 2
    orthoCam.right = w / 2
    orthoCam.top = h / 2
    orthoCam.bottom = -h / 2
    for (const c of [persp, orthoCam]) {
      c.lookAt(target.current)
      c.updateProjectionMatrix()
    }
    set({ camera })
    tween.current = null
    lastView.current = undefined
  }, [camera, get, set, persp, orthoCam])

  // New controls are made when the camera changes: give them the current target.
  useEffect(() => {
    const c = controls.current
    if (!c) return
    c.target.copy(target.current)
    c.update()
    const stop = () => {
      tween.current = null
    }
    c.addEventListener('start', stop)
    return () => c.removeEventListener('start', stop)
  }, [camera])

  useEffect(() => {
    pending.current = true
  }, [p.frameKey])

  // Camera commands from the toolbar, keys and double-click.
  useEffect(() => {
    const req = p.request
    if (!req) return
    if (pending.current) {
      deferred.current = req
      return
    }
    run(req)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.request, get])

  function run(req: CamRequest, fromPose?: Pose) {
    const s = latest.current
    const cam = get().camera
    const { width: w, height: h } = get().size
    const isOrtho = (cam as THREE.OrthographicCamera).isOrthographicCamera === true
    const from = fromPose ?? currentPose(cam, controls.current?.target ?? target.current)
    const all = box3(s.bounds, s.centre)
    let box = all
    let dir = from.dir
    let padding = 1.06
    switch (req.cmd.kind) {
      case 'preset':
        dir = PRESET_DIR[req.cmd.view]
        break
      case 'home':
        dir = PRESET_DIR['3d']
        break
      case 'fitAll':
        break
      case 'focus':
        if (s.focusBox) {
          box = atLeast(box3(s.focusBox, s.centre), 1.4)
          padding = 1.35
        }
        break
      case 'clash':
        if (!s.focusBox) return
        box = atLeast(box3(s.focusBox, s.centre), 1.2)
        dir = CLASH_DIR
        padding = 1.3
        break
      case 'element': {
        const b = s.elementBox(req.cmd.id)
        if (b) {
          box = atLeast(box3(b, s.centre), 0.8)
          padding = 1.25
        }
        break
      }
    }
    const to = fitPose(box, dir, isOrtho, w, h, padding)
    tween.current = { t0: performance.now(), from, to }
    lastView.current = undefined
  }

  useFrame((state) => {
    const c = controls.current
    const cam = state.camera
    if (!c) return
    const s = latest.current
    if (pending.current && state.size.width > 0 && state.size.height > 0) {
      pending.current = false
      const isOrtho = (cam as THREE.OrthographicCamera).isOrthographicCamera === true
      const pose = fitPose(box3(s.bounds, s.centre), PRESET_DIR['3d'], isOrtho, state.size.width, state.size.height, 1.06)
      tween.current = { t0: performance.now() - TWEEN_MS, from: pose, to: pose }
      const later = deferred.current
      deferred.current = null
      if (later) {
        cam.position.copy(pose.target).addScaledVector(pose.dir, pose.dist)
        c.target.copy(pose.target)
        run(later, pose)
      }
    }
    const tw = tween.current
    if (tw) {
      const t = Math.min(1, (performance.now() - tw.t0) / TWEEN_MS)
      const e = ease(t)
      const tgt = tw.from.target.clone().lerp(tw.to.target, e)
      const q = new THREE.Quaternion().setFromUnitVectors(tw.from.dir, tw.to.dir)
      const dir = tw.from.dir.clone().applyQuaternion(new THREE.Quaternion().slerp(q, e))
      const dist = THREE.MathUtils.lerp(tw.from.dist, tw.to.dist, e)
      cam.position.copy(tgt).addScaledVector(dir, dist)
      if ((cam as THREE.OrthographicCamera).isOrthographicCamera) {
        const o = cam as THREE.OrthographicCamera
        o.zoom = THREE.MathUtils.lerp(tw.from.zoom, tw.to.zoom, e)
        o.updateProjectionMatrix()
      }
      c.target.copy(tgt)
      cam.lookAt(tgt)
      if (t >= 1) tween.current = null
    }
    target.current.copy(c.target)
    if (!tween.current) {
      const v = matchPreset(cam.position.clone().sub(c.target).normalize())
      if (v !== lastView.current) {
        lastView.current = v
        s.onView(v)
      }
    }
  })

  return (
    <OrbitControls
      ref={controls}
      camera={camera}
      makeDefault
      enableDamping
      dampingFactor={0.09}
      rotateSpeed={0.8}
      zoomSpeed={0.9}
      panSpeed={0.9}
      screenSpacePanning
      zoomToCursor
      minDistance={0.2}
      maxDistance={400}
      minZoom={2}
      maxZoom={20000}
      autoRotate={p.autoRotate}
      autoRotateSpeed={0.6}
    />
  )
}
