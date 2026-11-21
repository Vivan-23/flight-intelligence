import type {Airport} from './types';

/** Synthetic display weather, never used as a real measurement or ML input.
 * Stable by airport and simulated hour; interpolated to avoid abrupt jumps. */
export function airportWeather(airport:Airport, timestamp:number){
 if(!Number.isFinite(timestamp)||timestamp<=0)return null;
 const date=new Date(timestamp), hour=timestamp/3600000, bucket=Math.floor(hour);
 const hash=(seed:string)=>{let value=2166136261;for(const c of seed)value=Math.imul(value^c.charCodeAt(0),16777619);return (value>>>0)/4294967295};
 const noise=(field:string)=>{
  const a=hash(`${airport.icaoCode}:${bucket}:${field}`),b=hash(`${airport.icaoCode}:${bucket+1}:${field}`);
  const t=hour-bucket,blend=t*t*(3-2*t);return a+(b-a)*blend;
 };
 const solarHour=(date.getUTCHours()+date.getUTCMinutes()/60+airport.longitude/15+24)%24;
 const seasonal=Math.cos(2*Math.PI*(date.getUTCMonth()-6)/12)*(airport.latitude>=0?1:-1);
 const latitude=Math.abs(airport.latitude);
 const temperature=Math.round(29-latitude*.48+seasonal*Math.min(12,latitude*.25)+5*Math.cos(2*Math.PI*(solarHour-14)/24)+(noise('temp')-.5)*4);
 const cloud=Math.round(noise('cloud')*100);
 const humidity=Math.round(35+noise('humidity')*60);
 const rain=cloud>72&&humidity>75;
 const fog=!rain&&humidity>87&&temperature<16&&solarHour<9;
 const wind=Math.round(2+noise('wind')*18);
 const direction=Math.round(noise('direction')*359);
 return {
  temperature,humidity,cloud,wind,direction,
  gust:wind+Math.round(noise('gust')*9),
  visibility:fog?1:rain?5:10+Math.round(noise('visibility')*15),
  pressure:Math.round(1005+noise('pressure')*18),
  condition:fog?'Fog':rain?'Rain':cloud>70?'Overcast':cloud>30?'Partly cloudy':'Clear',
  icon:fog?'≋':rain?'🌧':cloud>70?'☁':cloud>30?'⛅':solarHour>=6&&solarHour<18?'☀':'☾',
  timestamp:new Date(timestamp).toISOString(),
 };
}
