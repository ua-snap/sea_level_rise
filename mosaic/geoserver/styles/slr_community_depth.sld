<?xml version="1.0" encoding="UTF-8"?>
<!-- Depth below projected local mean sea level (ft) for layer slr_community_depth.
     Band (scenario x year) chosen per request with ENV=band:N; default 18 = Intermediate 2100.
     Band table: mosaic/slr_community_mosaic.json (layers.slr_community_depth.bands). -->
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" xmlns:ogc="http://www.opengis.net/ogc"
  xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.opengis.net/sld http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">
  <NamedLayer>
    <Name>slr_community_depth</Name>
    <UserStyle>
      <Name>slr_community_depth</Name>
      <Title>Depth below sea level (ft)</Title>
      <FeatureTypeStyle>
        <Rule>
          <RasterSymbolizer>
            <Opacity>1.0</Opacity>
            <ChannelSelection>
              <GrayChannel>
                <SourceChannelName>
                  <ogc:Function name="env">
                    <ogc:Literal>band</ogc:Literal>
                    <ogc:Literal>18</ogc:Literal>
                  </ogc:Function>
                </SourceChannelName>
              </GrayChannel>
            </ChannelSelection>
            <ColorMap type="intervals">
              <ColorMapEntry color="#000000" quantity="-9998" opacity="0" label="nodata"/>
              <ColorMapEntry color="#cde2fb" quantity="0.5" label="0–0.5 ft"/>
              <ColorMapEntry color="#9ec5f4" quantity="1" label="0.5–1 ft"/>
              <ColorMapEntry color="#6da7ec" quantity="2" label="1–2 ft"/>
              <ColorMapEntry color="#3987e5" quantity="3" label="2–3 ft"/>
              <ColorMapEntry color="#256abf" quantity="5" label="3–5 ft"/>
              <ColorMapEntry color="#184f95" quantity="8" label="5–8 ft"/>
              <ColorMapEntry color="#0d366b" quantity="100000" label="&gt; 8 ft"/>
            </ColorMap>
          </RasterSymbolizer>
        </Rule>
      </FeatureTypeStyle>
    </UserStyle>
  </NamedLayer>
</StyledLayerDescriptor>
