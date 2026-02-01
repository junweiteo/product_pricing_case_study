import React, { useState } from 'react'
import LoadPartnerData from '../features/loadPartnerData/LoadPartnerData'
import ComputeDQ from '../features/computeDQ/ComputeDQ'
import ExportBadRecords from '../features/exportBadRecords/ExportBadRecords'
import EnrichProduct from '../features/enrichProduct/EnrichProduct'
import Anomaly from '../features/anomaly/Anomaly'
import SearchPricing from '../features/searchPricing/SearchPricing'

const App: React.FC = () => {
  return (
    <div className="container">
      <div className="title">Product Pricing Analysis</div>
      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Load Partner Data</div>
        <LoadPartnerData />
      </div>

      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Compute Data Quality</div>
        <ComputeDQ />
      </div>

      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Export Bad Record</div>
        <ExportBadRecords />
      </div>

      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Pricing Anomaly Detection</div>
        <Anomaly />
      </div>

      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Search Pricing Records</div>
        <SearchPricing />
      </div>

      <div className="panel" style={{marginTop: 16}}>
        <div className="subtitle" style={{fontSize: 20}}>Upsert Pricing Records</div>
        <EnrichProduct />
      </div>
    </div>
  )
}

export default App
