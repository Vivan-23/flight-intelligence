import {expect,it} from 'vitest';
import {airportWeather} from '../src/airportWeather';
const airport={icaoCode:'VIDP',name:'Delhi',latitude:28.56,longitude:77.1};
it('reproduces the same weather when revisiting a historical instant',()=>{
 const at=Date.parse('2026-12-07T06:00:00Z');
 expect(airportWeather(airport,at)).toEqual(airportWeather(airport,at));
 expect(airportWeather(airport,at)).not.toEqual(airportWeather(airport,at+3600000));
});
it('provides bounded readings across seasons and airports',()=>{
 for(const lat of [-34,0,28,51])for(let month=0;month<12;month++){
  const w=airportWeather({...airport,latitude:lat},Date.UTC(2026,month,7,6))!;
  expect(w.humidity).toBeGreaterThanOrEqual(0);expect(w.humidity).toBeLessThanOrEqual(100);
  expect(w.visibility).toBeGreaterThan(0);expect(w.gust).toBeGreaterThanOrEqual(w.wind);
  expect(w.direction).toBeLessThan(360);
 }
 expect(airportWeather(airport,0)).toBeNull();
});
