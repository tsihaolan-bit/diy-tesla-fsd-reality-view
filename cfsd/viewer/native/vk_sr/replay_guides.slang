// A fractional history lookup can straddle a moving silhouette. Reject pixels
// for which any contributing tap still belongs to the previous foreground.
bool replayOwnsFootprint(uint slot, float2 previousPixel, float2 size, float owner)
{
  float2 topLeft = floor(previousPixel - 0.5);
  float2 f = frac(previousPixel - 0.5);
  for(int y=0; y<2; ++y)
    for(int x=0; x<2; ++x) {
      float weight = (x == 0 ? 1.0-f.x : f.x) * (y == 0 ? 1.0-f.y : f.y);
      if(weight <= 0.02) continue;
      float2 tap = topLeft + float2(x,y);
      if(any(tap < 0) || any(tap >= size)) return false;
      if(replayHistory(slot,uint2(tap)).y != owner) return false;
    }
  return true;
}

// Geometry-only history validation. The colour history is owned exclusively by NGX.
// Reprojection/depth-consistency adapted from Open Reality View temporal_stab.py
// (Nicolai Nielsen, PolyForm Noncommercial 1.0.0; see temporal-NOTICE.txt).
float2 replayRotate(float2 xz, float yaw)
{
  float s, c;
  sincos(yaw, s, c);
  return float2(c*xz.x+s*xz.y, -s*xz.x+c*xz.y);
}

// Inspect only raster buffers completed before this ray dispatch. Keep every
// foreground or unclassified edge and refuse a partially off-screen kernel.
bool isolatedStatic(uint2 pixel, float2 size)
{
  if(any(pixel < 2) || any(float2(pixel)+2 >= size)) return false;
  uint occupied = 0;
  for(int y=-2; y<=2; ++y)
    for(int x=-2; x<=2; ++x) {
      uint2 p = uint2(int2(pixel)+int2(x,y));
      float2 hit = replayDepth(p);
      uint id = replayId(p);
      if(id < assets.totalGlobalSplatCount) {
        ++occupied;
        if(replayLayer(id) != 0 || occupied > 2) return false;
      } else if(hit.y < 0.999) return false;
    }
  return true;
}

void writeReplayGuides(uint2 pixel, float2 size, inout float3 color)
{
  float2 picked = replayDepth(pixel);
  uint id = replayId(pixel);
  bool solid = picked.x > 0 && picked.x < 1 && id < assets.totalGlobalSplatCount;
  bool drop = solid && frameInfo.replayGuide.x == 2 && isolatedStatic(pixel,size);
  if(drop) { solid = false; picked.y = 1.0; }
  float2 sample = (float2(pixel)+0.5+pcRay.jitter)/size*2.0-1.0;
  float4 view = mul(float4(sample, solid ? picked.x : 0.5, 1.0), frameInfo.projInverse);
  view /= view.w;
  // For sky, omit all camera translation; an unresolved translucent edge has no usable history.
  float4 world = mul(float4(view.xyz, solid ? 1.0 : 0.0), frameInfo.viewInverse);
  if(drop) {
    color = replayClear(normalize(world.xyz));
  }
  float4 previous = world;
  float owner = solid ? 0.0 : -1.0;
  bool usable = solid || picked.y >= 0.999;
  if(!solid && !usable) owner = -2;
  if(solid) {
    if(replayLayer(id) != 0) {
      // Unknown foreground can reuse history only within this same exposure asset.
      owner = -3.0-float(replayLayer(id));
      int match = -1;
      for(uint i=0; i<frameInfo.replayGuide.y; ++i) {
        float4 center = frameInfo.replayCenter[i];
        float3 d = world.xyz-center.xyz;
        float2 local = replayRotate(d.xz,-center.w);
        if(all(abs(float3(local.x,d.y,local.y)) <= frameInfo.replayHalfId[i].xyz + 0.35)) {
          if(match>=0) { usable=false; break; }
          match=int(i);
        }
      }
      if(match>=0 && usable) {
        float4 a=frameInfo.replayCenter[match], b=frameInfo.replayPrevious[match];
        float signedID=frameInfo.replayHalfId[match].w;
        owner=abs(signedID);
        usable=signedID>0;
        float3 d=world.xyz-a.xyz;
        float2 xz=replayRotate(d.xz,b.w-a.w);
        previous.xyz=b.xyz+float3(xz.x,d.y,xz.y);
      }
    }
  }
  float4 curr = mul(mul(world,frameInfo.viewMatrix),frameInfo.projectionMatrix);
  float4 prev = mul(previous,frameInfo.prevViewProjMatrix);
  // IGNORED translations for sky leave clip.w positive for a forward ray.
  float2 motion=0;
  float2 prevPixel=0;
  bool inFront=prev.w>0.0001 && curr.w>0.0001;
  if(inFront) {
    motion=(prev.xy/prev.w-curr.xy/curr.w)*(0.5*size);
    prevPixel=(prev.xy/prev.w*0.5+0.5)*size-frameInfo.replayPrevJitter;
  }
  bool valid=!drop && usable && inFront && frameInfo.replayGuide.w==0
             && all(prevPixel>=0) && all(prevPixel<size);
  uint writeSlot=frameInfo.replayGuide.z;
  if(valid) valid = replayOwnsFootprint(1-writeSlot,prevPixel,size,owner);
  if(valid) {
    float2 old=replayHistory(1-writeSlot,uint2(prevPixel));
    valid=old.y==owner && (!solid || abs(old.x-prev.w)<=max(0.10,0.04*prev.w));
  }
  storeReplayGuides(pixel,writeSlot,float2(solid ? curr.w : 0.0,owner),
                    solid ? picked.x : 1.0,motion,valid);
}
