import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import {TrafficRangeCard,trafficRangeError} from '../src/SimulationControlPanel';
afterEach(cleanup);
describe('airborne traffic range',()=>{
 it('validates the range',()=>{
  expect(trafficRangeError(100,125)).toBeNull();
  expect(trafficRangeError(130,125)).toMatch(/greater/);
  expect(trafficRangeError(10,900)).toBeNull();
  expect(trafficRangeError(10,901)).toMatch(/900/);
  expect(trafficRangeError(-1,5)).toMatch(/0 or more/);
 });
 it('sends the chosen range',async()=>{
  const send=vi.fn().mockResolvedValue(undefined);
  render(<TrafficRangeCard status={{online:true,airborne:90}} send={send}/>);
  fireEvent.change(screen.getByLabelText('Minimum'),{target:{value:'100'}});
  fireEvent.change(screen.getByLabelText('Maximum'),{target:{value:'125'}});
  fireEvent.click(screen.getByRole('button',{name:'Apply range'}));
  await waitFor(()=>expect(send).toHaveBeenCalledWith({enabled:true,min:100,max:125}));
 });
 it('blocks an invalid range and shows the current target state',()=>{
  render(<TrafficRangeCard status={{online:true,airborne:120,trafficMin:100,trafficMax:125}} send={vi.fn()}/>);
  expect(screen.getByRole('status').textContent).toMatch(/120.*100–125.*in range/);
  fireEvent.change(screen.getByLabelText('Minimum'),{target:{value:'200'}});
  expect((screen.getByRole('button',{name:'Apply range'}) as HTMLButtonElement).disabled).toBe(true);
 });
 it('can return to following the schedule',async()=>{
  const send=vi.fn().mockResolvedValue(undefined);
  render(<TrafficRangeCard status={{online:true,airborne:50,trafficMin:100,trafficMax:125}} send={send}/>);
  fireEvent.click(screen.getByRole('button',{name:'Follow schedule'}));
  await waitFor(()=>expect(send).toHaveBeenCalledWith({enabled:false}));
 });
});
