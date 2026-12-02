// Raster inputs are immutable for this ray dispatch. The two history slots
// alternate only after a successful NGX evaluate.
float2 replayDepth(uint2 p) { return rasterDepthBuffer[p]; }
uint replayId(uint2 p) { return rasterSplatIdBuffer[p]; }
uint replayLayer(uint id)
{
  uint64_t address = assets.globalIndexTableAddress + uint64_t(id) * sizeof(GlobalSplatIndexEntry);
  return ((GlobalSplatIndexEntry*)address)->splatSetIndex;
}
float2 replayHistory(uint slot, uint2 p)
{
  return outImages[int(DlssImages::eHistory0)+int(slot)][p].xy;
}
void storeReplayGuides(uint2 pixel, uint slot, float2 history, float depth, float2 motion, bool valid)
{
  outImages[int(DlssImages::eHistory0)+int(slot)][pixel]=float4(history,0,0);
  outImages[int(DlssImages::eDlssDepth)][pixel]=float4(depth,0,0,0);
  outImages[int(DlssImages::eDlssMotion)][pixel]=float4(motion,0,0);
  outImages[int(DlssImages::eBiasCurrent)][pixel]=float4(valid ? 0.0 : 1.0,0,0,0);
}
float3 replayClear(float3 dir)
{
    float3 clear = 0;
    if(frameInfo.envMode != ENV_MODE_NONE) {
      if(frameInfo.envMode == ENV_MODE_HDR) dir = applyEnvRotation(dir,frameInfo.envRotation);
      float2 uv = frameInfo.envMode == ENV_MODE_HDR ? directionToHdrEquirectUV(dir) : directionToEquirectUV(dir);
      clear = skyTexture.SampleLevel(uv,0).rgb;
      if(frameInfo.envMode == ENV_MODE_HDR) clear *= frameInfo.envIntensity;
    }
    return max(float3(frameInfo.dlssMinRadianceThreshold),clear);
}
