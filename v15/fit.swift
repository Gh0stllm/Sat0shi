// Train signed heads in integer arithmetic on Apple silicon. Regtest data only.
import Foundation
import Metal
let src = """
#include <metal_stdlib>
using namespace metal;
kernel void fit(device const uint *data [[buffer(0)]],
                device uchar *output [[buffer(1)]],
                constant uint& start [[buffer(2)]],
                uint index [[thread_position_in_grid]]) {
    uint k=data[1],d=data[2],rows=data[3];
    uint i=start+index/k,j=index%k;
    device const uint* prior=data+4+k+1;
    device const uint* samples=prior+d;
    uint lo=data[4+j],hi=data[5+j],a=lo,b=hi;
    while(a<b) {
        uint m=(a+b)>>1;
        if(samples[3*m]<i) a=m+1; else b=m;
    }
    // 7 local neighbours and 8 class-wide samples per expert and topic.
    uint left=clamp(max(a,3u)-3,lo,hi-7);
    uint state=(i+1)*2654435761u+(j+1)*1013904223u;
    uint2 bits[15];
    for(uint t=0;t<15;t++) {
        state=state*1664525u+1013904223u;
        uint r=t<7 ? left+t : lo+(state%(hi-lo));
        bits[t]=uint2(samples[3*r+1],samples[3*r+2]);
    }
    for(uint h=0;h<5;h++) {
        uchar result=0;
        for(uint v=0;v<8;v++) {
            uint p=h*8+v, count=0;
            for(uint t=0;t<15;t++) count+=(bits[t][p/32]>>(p%32))&1;
            if(count*rows>15*prior[p]) result|=uchar(1<<v);
        }
        output[index*5+h]=result;
    }
}
"""
guard let gpu=MTLCreateSystemDefaultDevice(), let queue=gpu.makeCommandQueue() else {fatalError("No Metal device")}
let fn=try gpu.makeLibrary(source:src, options:nil).makeFunction(name:"fit")!
let pipe=try gpu.makeComputePipelineState(function:fn)
let rows=try Data(contentsOf:URL(fileURLWithPath:"local-data/rows.bin"))
let input=rows.withUnsafeBytes{gpu.makeBuffer(bytes:$0.baseAddress!,length:rows.count,options:.storageModeShared)!}
let h=input.contents().bindMemory(to:UInt32.self,capacity:4)
let n=Int(h[0]),k=Int(h[1]),step=8192
precondition(n%step==0 && k==99 && h[2]==40)
let buf=gpu.makeBuffer(length:step*k*5,options:.storageModeShared)!
let dst=URL(fileURLWithPath:"local-data/weights.part")
FileManager.default.createFile(atPath:dst.path,contents:nil)
let out=try FileHandle(forWritingTo:dst)
try out.truncate(atOffset:0)
var seconds=0.0
for first in stride(from:0,to:n,by:step) {
    let cmd=queue.makeCommandBuffer()!
    let en=cmd.makeComputeCommandEncoder()!
    en.setComputePipelineState(pipe)
    en.setBuffer(input,offset:0,index:0)
    en.setBuffer(buf,offset:0,index:1)
    var start=UInt32(first)
    en.setBytes(&start,length:4,index:2)
    en.dispatchThreads(MTLSize(width:step*k,height:1,depth:1),threadsPerThreadgroup:MTLSize(width:128,height:1,depth:1))
    en.endEncoding()
    cmd.commit()
    cmd.waitUntilCompleted()
    precondition(cmd.status == .completed)
    seconds+=cmd.gpuEndTime-cmd.gpuStartTime
    try out.write(contentsOf:Data(bytesNoCopy:buf.contents(),count:buf.length,deallocator:.none))
}
try out.close()
print(gpu.name,n*k*40,"signs",seconds,"GPU seconds")
