/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of Butterfly Solver.

    Butterfly Solver is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by the Free
    Software Foundation, either version 3 of the License, or (at your option)
    any later version.

Class
    Foam::solvers::grassCoverSourceModel

Description
    Runtime grass-cover heat and moisture sources for Butterfly UMCF cases.

SourceFiles
    grassCoverSourceModel.C

\*---------------------------------------------------------------------------*/

#ifndef grassCoverSourceModel_H
#define grassCoverSourceModel_H

#include "DynamicList.H"
#include "IOdictionary.H"
#include "Switch.H"
#include "fvMatrix.H"
#include "volFields.H"

namespace Foam
{
namespace solvers
{

class solarLoadMapModel;

class grassCoverSourceModel
{
    // Private Data

        //- Mesh that owns the grass-cover patches
        const fvMesh& mesh_;

        //- Boundary patch indices receiving grass-cover source terms
        DynamicList<label> patchIds_;

        //- Grass height per patch mapping [m]
        DynamicList<scalar> heights_;

        //- Leaf area index per patch mapping [-]
        DynamicList<scalar> leafAreaIndices_;

        //- Soil moisture fraction per patch mapping [-]
        DynamicList<scalar> soilMoistures_;

        //- Owner cells receiving grass-cover source terms
        DynamicList<label> cells_;

        //- Sensible plus latent heat source power per cell [W]
        DynamicList<scalar> heatPowers_;

        //- Water-vapour mass source per cell [kg/s]
        DynamicList<scalar> moistureMassFlows_;

        //- Total heat source power [W]
        scalar totalHeatPower_;

        //- Total water-vapour source [kg/s]
        scalar totalMoistureMassFlow_;

        //- True when grass source terms are active
        Switch active_;

        //- True after the source log has been written
        mutable bool sourceLogged_;


    // Private Member Functions

        //- Read grassProperties and validate source mappings
        void read();

        //- Saturation vapour pressure [Pa] from temperature [K]
        scalar saturationVapourPressure(const scalar T) const;

public:

    // Constructors

        //- Construct from mesh and constant/grassProperties
        grassCoverSourceModel(const fvMesh& mesh);

        //- Disallow default bitwise copy construction
        grassCoverSourceModel(const grassCoverSourceModel&) = delete;


    //- Destructor
    ~grassCoverSourceModel();


    // Member Functions

        //- Recalculate heat and moisture sources from current flow fields
        void correct
        (
            const volScalarField& T,
            const volScalarField& w,
            const volVectorField& U,
            const solarLoadMapModel& solarLoadMap
        );

        //- Add grass heat source terms to the energy equation
        void addEnergySup(fvScalarMatrix& eqn) const;

        //- Add grass water-vapour source terms to the moisture equation
        void addMoistureSup(fvScalarMatrix& eqn) const;


    // Member Operators

        //- Disallow default bitwise assignment
        void operator=(const grassCoverSourceModel&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
