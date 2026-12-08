import {useState} from 'react';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup,within} from '@testing-library/react';
import {FlightFilters} from '../src/FlightFilters';
import {emptyFilters,matchesAirportGroups} from '../src/domain';
import type {Airport} from '../src/types';
const a=(icaoCode:string,country:string):Airport=>({icaoCode,name:icaoCode,country,latitude:20,longitude:77});
const airports={VIDP:a('VIDP','IN'),VEPT:a('VEPT','India'),VABB:a('VABB','IN'),VOMM:a('VOMM','IN'),EGLL:a('EGLL','GB'),OMDB:a('OMDB','AE')};
afterEach(cleanup);
function Harness(){const [value,onChange]=useState({...emptyFilters});return <FlightFilters value={value} onChange={onChange} flights={[]} airports={airports}/>}
describe('airport filters',()=>{
 it('supports independent directions, multiple regions and expandable airport selection',()=>{
  render(<Harness/>);const origin=screen.getByRole('group',{name:'Origin'}), dest=screen.getByRole('group',{name:'Destination'});
  fireEvent.click(within(origin).getByLabelText('North'));fireEvent.click(within(origin).getByLabelText('East'));
  expect((within(origin).getByLabelText('North') as HTMLInputElement).checked).toBe(true);
  expect((within(origin).getByLabelText('East') as HTMLInputElement).checked).toBe(true);
  expect((within(dest).getByLabelText('North') as HTMLInputElement).checked).toBe(false);
  fireEvent.click(within(dest).getByLabelText('International'));fireEvent.click(within(dest).getByText('International airports (all)'));
  fireEvent.click(within(dest).getByLabelText('EGLL · EGLL'));
  expect(within(dest).getByText('International airports (1 selected)')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Reset filters'}));
  expect((within(origin).getByLabelText('North') as HTMLInputElement).checked).toBe(false);
 });
 it('combines regions and international airports as a union',()=>{
  expect(matchesAirportGroups('VIDP',['north','international'],['EGLL'],airports)).toBe(true);
  expect(matchesAirportGroups('EGLL',['north','international'],['EGLL'],airports)).toBe(true);
  expect(matchesAirportGroups('OMDB',['north','international'],['EGLL'],airports)).toBe(false);
  expect(matchesAirportGroups('VEPT',['north','east'],[],airports)).toBe(true);
  expect(matchesAirportGroups('VABB',['north','east'],[],airports)).toBe(false);
 });
 it('restricts selected domestic airports without changing other groups',()=>{
  expect(matchesAirportGroups('VABB',['domestic','international'],['VIDP'],airports)).toBe(false);
  expect(matchesAirportGroups('VIDP',['domestic','international'],['VIDP'],airports)).toBe(true);
  expect(matchesAirportGroups('OMDB',['domestic','international'],['VIDP'],airports)).toBe(true);
  expect(matchesAirportGroups('UNKNOWN',['international'],[],airports)).toBe(false);
 });
});
