<script setup lang="ts">
defineProps<{
  pose: 'walking' | 'resting' | 'eating' | 'playing' | 'standing'
  own?: boolean
  left: boolean
  paused: boolean
}>()
</script>

<template>
  <div class="hiker" :class="[pose, { own, left, paused }]" aria-hidden="true">
    <div class="person">
      <i class="leg back" /><i class="leg" />
      <i class="arm back" />
      <i class="coat" />
      <div class="head">
        <span class="face"><i class="eyes" /></span>
        <span class="hat" />
      </div>
      <i class="arm" />
      <template v-if="pose === 'eating'"><i class="bowl" /><i class="spoon" /></template>
      <i v-if="pose === 'playing'" class="ball" />
      <i v-if="pose === 'resting'" class="sleep">z</i>
    </div>
  </div>
</template>

<style scoped>
.hiker {
  --ink: #3c4235;
  --cap: #ff7795;
  --coat: #df476c;
  --trim: #ffccd6;
  --skin: #ffe4c0;
  --hair: #623f35;
  position: absolute;
  left: -23px;
  top: -54px;
  width: 46px;
  height: 54px;
  pointer-events: none;
  filter: drop-shadow(0 1px 1px #28362433);
}
.own {
  --cap: #47cc7c;
  --coat: #138251;
  --trim: #b8f7c2;
  --hair: #383630;
}
.left {
  transform: scaleX(-1);
}
.hiker *,
.hiker::after,
.hiker *::before,
.hiker *::after {
  position: absolute;
  display: block;
  box-sizing: border-box;
}
.hiker::after {
  content: '';
  inset: auto 8px -3px;
  height: 7px;
  border-radius: 100%;
  background: #233b2d38;
  z-index: -1;
}
.person {
  inset: 0;
  filter: drop-shadow(0 1px white) drop-shadow(1px 0 white) drop-shadow(-1px 0 white)
    drop-shadow(0 -1px white);
  transform-origin: bottom;
  animation: sway 1.6s ease-in-out infinite;
}
.head {
  top: 3px;
  left: 6px;
  width: 34px;
  height: 31px;
  border-radius: 54% 56% 48% 42%;
  background: var(--hair);
  box-shadow: -3px 3px 0 -1px var(--hair);
  transform-origin: center bottom;
}
.face {
  inset: 12px 1px 1px 4px;
  border-radius: 8px 8px 50% 50%;
  background:
    radial-gradient(ellipse 3px 2px at 15% 58%, #ffb091 96%, transparent),
    radial-gradient(ellipse 3px 2px at 87% 58%, #ffb091 96%, transparent), var(--skin);
}
.face::after {
  content: '';
  border-bottom: 1.8px solid var(--ink);
  width: 5px;
  height: 5px;
  bottom: 4px;
  left: 13px;
  border-radius: 100%;
}
.eyes {
  width: 3px;
  height: 5px;
  top: 4px;
  left: 7px;
  border-radius: 50%;
  background: var(--ink);
  box-shadow: 13px 0 var(--ink);
  animation: blink 3s ease-in-out infinite;
}
.hat {
  inset: -2px 0 auto -1px;
  height: 16px;
  background: radial-gradient(circle at 65% 60%, #fff 2px, transparent 2.6px), var(--cap);
  border: 1.4px solid var(--ink);
  border-radius: 26px 26px 6px 4px;
  box-shadow: inset 5px -1px var(--coat);
}
.hat::before,
.hat::after {
  content: '';
  border: 1.4px solid var(--ink);
  background: var(--coat);
  border-radius: 60%;
}
.hat::before {
  inset: -4px 13px auto;
  height: 5px;
}
.hat::after {
  inset: auto -6px -3px 12px;
  height: 6px;
}
.coat {
  left: 13px;
  width: 20px;
  top: 31px;
  height: 16px;
  background: var(--coat);
  border-radius: 38% 40% 6px 6px;
  border: 1.6px solid var(--ink);
  box-shadow:
    inset 0 5px #ffe27b,
    inset 3px 0 var(--cap),
    -4px -1px var(--trim),
    -5px -1px var(--ink);
}
.arm,
.leg {
  top: 36px;
  left: 9px;
  width: 8px;
  height: 10px;
  background: linear-gradient(var(--cap) 55%, var(--skin) 55%);
  border: 1.5px solid var(--ink);
  border-radius: 6px;
  transform-origin: top;
  transform: rotate(18deg);
}
.leg {
  top: 44px;
  left: 15px;
  height: 10px;
  border-radius: 5px 5px 4px 4px;
  transform: rotate(4deg);
  background: linear-gradient(var(--ink) 48%, #fff 48%);
}
.leg.back {
  left: 24px;
  transform: rotate(-4deg);
}
.arm.back {
  left: 29px;
  transform: rotate(-18deg);
}
.walking .person {
  animation: bounce 0.31s ease-in-out infinite;
}
.walking .leg,
.walking .arm {
  animation: stride 0.62s ease-in-out infinite;
}
.walking .leg.back,
.walking .arm:not(.back) {
  animation-delay: -0.31s;
}
.resting .head {
  transform: rotate(-12deg);
  animation: nod 2s ease-in-out infinite;
}
.resting .eyes {
  height: 2px;
  top: 6px;
  animation: none;
}
.resting .leg {
  transform: rotate(-61deg);
}
.resting .person {
  transform: translateY(4px);
  animation: none;
}
.sleep {
  color: var(--ink);
  top: 0;
  right: -3px;
  font-size: 14px;
  font-weight: 900;
  transform: rotate(14deg);
  animation: snooze 1.6s ease-in-out infinite;
}
.eating .arm:not(.back) {
  transform: rotate(-54deg);
}
.bowl {
  left: 20px;
  top: 34px;
  width: 20px;
  height: 10px;
  border: 1.5px solid var(--ink);
  border-radius: 2px 2px 10px 10px;
  background: linear-gradient(#fff 35%, #ff9944 35%);
}
.spoon {
  left: 32px;
  top: 32px;
  width: 12px;
  height: 3px;
  border-radius: 2px;
  background: var(--ink);
  transform-origin: right;
  animation: scoop 1.1s ease-in-out infinite;
}
.spoon::after {
  content: '';
  background: #ffce5f;
  left: -4px;
  top: -2px;
  width: 7px;
  height: 6px;
  border: 1px solid var(--ink);
  border-radius: 100%;
}
.playing .person {
  animation: bounce 0.85s ease-in-out infinite;
}
.playing .arm {
  transform: rotate(130deg);
}
.playing .arm.back {
  transform: rotate(-110deg);
}
.ball {
  top: 37px;
  right: -6px;
  width: 13px;
  height: 13px;
  border: 1.5px solid var(--ink);
  border-radius: 100%;
  background: conic-gradient(#fc6740 25%, white 25% 50%, #ffce5f 50% 75%, white 75%);
  animation: toss 0.85s ease-in-out infinite;
}
.hiker.paused * {
  animation-play-state: paused;
}
@keyframes blink {
  46%,
  54% {
    transform: scaleY(1);
  }
  50% {
    transform: scaleY(0.15);
  }
}
@keyframes sway {
  50% {
    transform: scaleY(0.96);
  }
}
@keyframes bounce {
  50% {
    transform: translateY(-3px);
  }
}
@keyframes stride {
  0%,
  100% {
    transform: rotate(-43deg);
  }
  50% {
    transform: rotate(43deg);
  }
}
@keyframes nod {
  50% {
    transform: rotate(-3deg) translateY(1px);
  }
}
@keyframes snooze {
  0%,
  100% {
    opacity: 0.2;
  }
  60% {
    transform: translate(1px, -9px) scale(1.15);
    opacity: 1;
  }
}
@keyframes scoop {
  0%,
  100% {
    transform: rotate(-12deg);
  }
  50%,
  63% {
    transform: translate(-3px, -1px) rotate(24deg);
  }
}
@keyframes toss {
  50% {
    transform: translate(0, -32px) rotate(210deg);
  }
}
</style>
