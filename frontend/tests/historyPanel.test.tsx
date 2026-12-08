import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {HistoryPanel} from '../src/HistoryPanel';
afterEach(()=>{cleanup();vi.unstubAllGlobals()});
const first='2026-11-07T05:00:00Z',last='2026-11-07T06:00:00Z';
function mockFetch(){
 const fetcher=vi.fn(async(url:string)=>({ok:true,json:async()=>url.endsWith('/runs')?[{prefix:'run',first,last},{prefix:'old',first,last}]:url.includes('/range')?{first,last}:url.includes('/snapshot')?{flights:[{flightId:'old-flight',timestampUtc:last}]}:{flightId:'old-flight'}}));
 vi.stubGlobal('fetch',fetcher);return fetcher;
}
it('lets someone choose a saved period and view its aircraft',async()=>{
 const fetcher=mockFetch(),onSnapshot=vi.fn();
 render(<HistoryPanel prefix="run" onSnapshot={onSnapshot} onLive={()=>{}} onClose={()=>{}}/>);
 await screen.findByText('Show aircraft at this time');
 fireEvent.change(screen.getByLabelText('Saved period'),{target:{value:'old'}});
 fireEvent.click(await screen.findByText('Show aircraft at this time'));
 await waitFor(()=>expect(onSnapshot).toHaveBeenCalledWith(Date.parse(last),[{flightId:'old-flight',timestampUtc:last}],[{flightId:'old-flight'}]));
 expect(fetcher.mock.calls.some(([url])=>url.includes('/snapshot')&&url.includes('runPrefix=old'))).toBe(true);
});
it('moves the history time with the simple slider controls',async()=>{
 mockFetch();
 render(<HistoryPanel prefix="run" onSnapshot={()=>{}} onLive={()=>{}} onClose={()=>{}}/>);
 await screen.findByText('Show aircraft at this time');
 const slider=screen.getByLabelText('Choose historical time') as HTMLInputElement;
 const before=Number(slider.value);
 fireEvent.click(screen.getByText('← 10 min'));
 expect(Number(slider.value)).toBe(before-600_000);
});
