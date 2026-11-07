import {describe,it,expect} from 'vitest';import {isNight,nextSolarEvent} from '../src/SolarTiles';
describe('solar map theme',()=>{it('uses daylight near local noon and night at local midnight',()=>{expect(isNight(new Date('2026-03-20T06:30:00Z'),28.6,77.2)).toBe(false);expect(isNight(new Date('2026-03-20T18:30:00Z'),28.6,77.2)).toBe(true)});it('responds to map longitude',()=>{const d=new Date('2026-03-20T12:00:00Z');expect(isNight(d,0,0)).toBe(false);expect(isNight(d,0,180)).toBe(true)})});

describe('next simulated solar transition',()=>{it('shows sunset by day and sunrise by night',()=>{expect(nextSolarEvent(new Date('2026-03-20T06:30:00Z'),28.6,77.2).label).toMatch(/^Sunset /);expect(nextSolarEvent(new Date('2026-03-20T18:30:00Z'),28.6,77.2).label).toMatch(/^Sunrise /)})});

it('labels transition times in India Standard Time',()=>{expect(nextSolarEvent(new Date('2026-03-20T06:30:00Z'),22.5,79).label).toMatch(/IST$/)})
