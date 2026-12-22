<?xml version="1.0" encoding="UTF-8"?>
<!-- When each area falls below sea level, for layer slr_community_first_inundated.
     Band chosen per request with ENV=band:N: 1 = Low, 2 = Intermediate (default), 3 = High.
     Pixel values: year first inundated (2020 = already in 2020), 1 = inundated in 2020 but not in 2100,
     0 = nodata. Interval edges sit between the integer codes, so each code falls in exactly one class. -->
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" xmlns:ogc="http://www.opengis.net/ogc"
  xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.opengis.net/sld http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">
  <NamedLayer>
    <Name>slr_community_first_inundated</Name>
    <UserStyle>
      <Name>slr_community_first_inundated</Name>
      <Title>When each area falls below sea level</Title>
      <FeatureTypeStyle>
        <Rule>
          <RasterSymbolizer>
            <Opacity>1.0</Opacity>
            <ChannelSelection>
              <GrayChannel>
                <SourceChannelName>
                  <ogc:Function name="env">
                    <ogc:Literal>band</ogc:Literal>
                    <ogc:Literal>2</ogc:Literal>
                  </ogc:Function>
                </SourceChannelName>
              </GrayChannel>
            </ChannelSelection>
            <ColorMap type="intervals">
              <ColorMapEntry color="#000000" quantity="0.5" opacity="0" label="nodata"/>
              <ColorMapEntry color="#e599f7" quantity="1.5" label="Above sea level by 2100 (land rising)"/>
              <ColorMapEntry color="#a5d8ff" quantity="2025" opacity="0.55" label="Below sea level in 2020 (mostly existing water)"/>
              <ColorMapEntry color="#a51d1d" quantity="2055" label="Newly below sea level 2030–2050"/>
              <ColorMapEntry color="#e8590c" quantity="2085" label="Newly below sea level 2060–2080"/>
              <ColorMapEntry color="#ffd43b" quantity="2105" label="Newly below sea level 2090–2100"/>
            </ColorMap>
          </RasterSymbolizer>
        </Rule>
      </FeatureTypeStyle>
    </UserStyle>
  </NamedLayer>
</StyledLayerDescriptor>
