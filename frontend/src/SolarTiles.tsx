import {useEffect,useMemo} from 'react';
import {TileLayer,useMapEvents} from 'react-leaflet';
type SolarEvent={night:boolean;label:string};
/** Solar calculations use simulation UTC time and central India. */
export function isNight(date:Date,lat:number,lon:number){
 const start=Date.UTC(date.getUTCFullYear(),0,0);const day=Math.floor((date.getTime()-start)/86400000);const radians=Math.PI/180;
 const declination=23.44*Math.sin(2*Math.PI*(284+day)/365)*radians;
 const solarHour=date.getUTCHours()+date.getUTCMinutes()/60+date.getUTCSeconds()/3600+lon/15;
 const hourAngle=(solarHour-12)*15*radians; const phi=lat*radians;
 const elevation=Math.asin(Math.sin(phi)*Math.sin(declination)+Math.cos(phi)*Math.cos(declination)*Math.cos(hourAngle))/radians;
 return elevation < -.833;
}
/** Next approximate sunrise/sunset; solar elevation excludes terrain/weather. */
export function nextSolarEvent(date:Date,lat:number,lon:number):SolarEvent {
 const night=isNight(date,lat,lon), rad=Math.PI/180, start=Date.UTC(date.getUTCFullYear(),date.getUTCMonth(),date.getUTCDate());
 const candidates:number[]=[];
 for(let offset=-1;offset<=2;offset++){
  const midnight=start+offset*86400000, dayDate=new Date(midnight), first=Date.UTC(dayDate.getUTCFullYear(),0,0), day=Math.floor((midnight-first)/86400000);
  const dec=23.44*Math.sin(2*Math.PI*(284+day)/365)*rad, phi=Math.max(-89.9,Math.min(89.9,lat))*rad;
  const cos=(Math.sin(-.833*rad)-Math.sin(phi)*Math.sin(dec))/(Math.cos(phi)*Math.cos(dec));
  if(cos < -1 || cos > 1)continue;
  const hours=Math.acos(cos)/rad/15, solarNoon=12-lon/15;
  candidates.push(midnight+(solarNoon+(night?-hours:hours))*3600000);
 }
 const next=candidates.filter(t=>t>date.getTime()).sort((a,b)=>a-b)[0];
 return {night,label:next===undefined?(night?'Polar night':'Polar daylight'):(night?'Sunrise ':'Sunset ')+new Date(next).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'})+' IST'};
}
export function SolarTiles({simulationTime,onSolarChange}:{simulationTime:number;onSolarChange:(value:SolarEvent|null)=>void}){
 const map=useMapEvents({});
 const event=useMemo(()=>simulationTime?nextSolarEvent(new Date(simulationTime),22.5,79):null,[simulationTime]);
 useEffect(()=>{onSolarChange(event)},[event,onSolarChange]);
 useEffect(()=>{map.getContainer().classList.toggle("solar-night",Boolean(event?.night));return()=>map.getContainer().classList.remove("solar-night")},[map,event?.night]);
 return <TileLayer className="solar-tiles" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"/>;
}
